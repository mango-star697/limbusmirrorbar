import unittest

from geodeonbar import schemadata as D
from geodeonbar import schemaocr as O


class PoolTest(unittest.TestCase):
    def test_floors_and_counts(self):
        self.assertEqual(sorted(D.POOL), list(range(2, 16)))
        self.assertEqual([len(D.POOL[f]) for f in (2, 3, 4, 5)], [6, 7, 8, 9])

    def test_table_floor(self):
        self.assertEqual(D.table_floor("h3"), 4)
        self.assertEqual(D.table_floor("f1"), 2)
        self.assertIsNone(D.table_floor("hard"))
        self.assertIsNone(D.table_floor("normal"))

    def test_duplicate_effects(self):
        # 기본/최종 위력 +1 을 공격 레벨 +3 으로 치니, 4층의 '예리 III' 와 '최종 위력 증폭' 은 계산상 같은 효과다 (그 외엔 겹치지 않는다)
        dup = []
        for f in (2, 3, 4, 5):
            seen = {}
            for e in D.POOL[f]:
                k = tuple(e[x] for x in D.KEYS)
                if k in seen:
                    dup.append((f, seen[k], e["name"]))
                seen[k] = e["name"]
            zeros = [k for k in seen if not any(k)]
            self.assertLessEqual(len(zeros), 1, f)
        self.assertEqual(dup, [(4, "예리 III", "최종 위력 증폭")])

    def test_power_counts_as_attack_level(self):
        by = {e["name"]: e for e in D.POOL[4]}
        self.assertEqual((by["기본 위력 증폭"]["Ak"], by["최종 위력 증폭"]["Ak"], by["합 위력 증폭"]["Ak"]), (3, 3, 0))
        by6 = {e["name"]: e for e in D.POOL[6]}
        self.assertEqual(by6["기본 위력 증강 II"]["Ak"], 4)  # 기본 위력 +1 (=3) + 공격 레벨 +1

    def test_snap(self):
        e, exact = D.snap(dict(Ak=0, Df=3, hp=7.5, tk=0, dm=0), 4)
        self.assertEqual((e["name"], exact), ("강인함 IV", True))
        # 체력을 한 단계(2.5%) 잘못 읽어도 가장 가까운 고난으로 맞춘다
        e, exact = D.snap(dict(Ak=0, Df=3, hp=10, tk=0, dm=0), 4)
        self.assertEqual((e["name"], exact), ("강인함 IV", False))
        # 층을 모르면 맞추지 않는다
        self.assertEqual(D.snap(dict(Df=3), None), (None, False))
        # 너무 다르면 맞추지 않는다
        self.assertEqual(D.snap(dict(Ak=9, Df=9, hp=50, tk=0, dm=0), 4), (None, False))

    def test_read_cards_uses_pool(self):
        from PIL import Image
        rows = O.read_cards(Image.new("RGB", (1707, 995)), 2, lambda im: "방어 레벨 +3, 최대 체력 +7.5%", 4)
        self.assertEqual([(r.name, r.snapped, r.Df, r.hp) for r in rows], [("강인함 IV", 1, 3.0, 7.5)] * 2)

    def test_dropped_level_is_not_snapped(self):
        # 6층 '육체 강화 IV'(공격 3·방어 3) 에서 레벨 글자를 못 읽어 체력/피해량만 남아도 엉뚱한 고난(최종 위력 증강 II)으로 맞추면 안 된다
        e, _ = D.snap(dict(Ak=0, Df=0, hp=7.5, tk=0, dm=5), 6)
        self.assertIsNone(e)
        e, exact = D.snap(dict(Ak=3, Df=3, hp=7.5, tk=0, dm=5), 6)
        self.assertEqual((e["name"], exact), ("육체 강화 IV", True))

    def test_real_floor5_names(self):
        # 실제 하드 화면(진단 파일)에서 확인한 이름: 표의 '육체 강화 IV' 는 게임에서 III 였다
        e, exact = D.snap(dict(Ak=3, Df=2, hp=10, tk=0, dm=0), 5)
        self.assertEqual((e["name"], exact), ("육체 강화 III", True))
        e, _ = D.snap(dict(Ak=3, Df=0, hp=15, tk=0, dm=0), 5)
        self.assertEqual(e["name"], "예리 IV")

    def test_identify_by_name_when_numbers_dropped(self):
        # 실제 화면: '육체 강화 IV' 카드에서 공격/방어 레벨을 못 읽고 체력·피해량만 읽힌 경우
        txt = "육체 강화 IV\n공격 레벨 +3, 방어 레벨\n+3, 최대 체력 +7.5%,\n가하는 피해량 +5%"
        part = dict(Ak=0, Df=0, hp=7.5, tk=0, dm=5)
        for fl in (None, 6):
            e, exact = D.identify(txt, part, fl)
            self.assertEqual((e["name"], e["Ak"], e["Df"], e["hp"], e["dm"]), ("육체 강화 IV", 3, 3, 7.5, 5), fl)
            self.assertFalse(exact)  # 일부는 이름으로 채웠다
        # 층 번호가 다른 층의 같은 이름이면 층 목록 밖이라 못 찾는다
        self.assertEqual(D.identify(txt, part, 3), (None, False))
        # OCR 이 로마자를 흔들어도 숫자로 버틴다 (IV -> lV)
        e, _ = D.identify("육체 강화 lV 최대 체력 +7.5%", part, None)
        self.assertEqual(e["name"], "육체 강화 IV")
        # 같은 이름이 층마다 있어도 읽은 체력으로 가른다 (합 위력 증강 IV: 7층 10%, 8층 20%)
        e, _ = D.identify("합 위력 증강 IV 최대 체력 +20%", dict(Ak=0, Df=0, hp=20, tk=0, dm=7.5), None)
        self.assertEqual((e["hp"], e["dm"]), (20, 7.5))
        # 이름을 못 읽으면 이름 찾기는 포기
        self.assertEqual(D.identify("공격 레벨 +3", dict(Ak=3), None), (None, False))

    def test_blind_zero_is_not_snapped(self):
        from PIL import Image
        rows = O.read_cards(Image.new("RGB", (1707, 995)), 1, lambda im: "", 2)
        self.assertEqual(rows[0].snapped, 0)
        self.assertEqual(rows[0].name, "")


if __name__ == "__main__":
    unittest.main()
