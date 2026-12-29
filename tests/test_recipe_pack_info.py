import unittest
from pathlib import Path

from PIL import Image

from geodeonbar import keywordicons
from geodeonbar.synthdata import SYNTH


class RecipePackInfoTest(unittest.TestCase):
    def test_pack_gift_keywords(self):
        for name, kw in [("굴절 유리관", "침잠"), ("분홍 꽃잎", "침잠"), ("부리 모양 목걸이", "출혈"),
                         ("귀신 들린 신발", "침잠"), ("얼어붙은 아우성", "침잠"), ("찢어진 밴돌리어", "관통")]:
            self.assertEqual(keywordicons.keyword_of(name), kw, name)
        self.assertIsNone(keywordicons.keyword_of("도착증"))  # 범용은 키워드 없음

    def test_desperado_ingredients_have_keywords(self):
        r = next(x for x in SYNTH if x["name"] == "데스페라도")
        for n in r["recipe"]:
            self.assertTrue(keywordicons.keyword_of(n), n)



class AttackIconBrightTest(unittest.TestCase):
    def test_attack_type_fill_is_brighter_but_outline_stays_dark(self):
        import numpy as np
        from PIL import Image
        from geodeonbar.stopwatch_assets import asset_path
        for k in keywordicons.ATTACK_TYPES:
            raw = np.asarray(Image.open(asset_path(f"keyword_icons/{k}.webp")).convert("RGBA")).astype(float)
            new = np.asarray(keywordicons.icon(k)).astype(float)
            lum = lambda a: (a[..., :3] @ [.299, .587, .114])
            m = raw[..., 3] > 40
            fill = m & (lum(raw) > 100)  # 속살
            self.assertGreater(lum(new)[fill].mean(), lum(raw)[fill].mean() + 25, k)
            dark = m & (lum(raw) < 30)
            self.assertLess(abs(lum(new)[dark].mean() - lum(raw)[dark].mean()), 8, k)
            self.assertTrue((new[..., 3] == raw[..., 3]).all())  # 투명도는 그대로
        self.assertEqual(keywordicons.icon("화상").tobytes(), Image.open(asset_path("keyword_icons/화상.webp")).convert("RGBA").tobytes())


if __name__ == "__main__":
    unittest.main()


class CursedGiftTest(unittest.TestCase):
    def test_cursed_pairs_in_catalog(self):
        from geodeonbar import giftcatalog
        from geodeonbar.repository import PackRepository
        rows = {r["name"]: r for r in giftcatalog.from_repo(PackRepository(Path(__file__).resolve().parents[1] / "LimbusOverlay"))}
        for cur, rel in [("귀기 서린 환도", "신검합일"), ("빛바랜 건틀릿", "황금빛 시간"), ("그날의 기록", "가능성")]:
            self.assertEqual(rows[cur]["curse_to"], rel)
            self.assertEqual(rows[rel]["curse_from"], cur)
            self.assertIn("전투를 6회 승리할 시", rows[cur]["effect"])
            self.assertTrue(rows[rel]["effect"])
        self.assertIn("호흡 위력 20 얻음 (턴당 1회)", rows["가능성"]["effect"])
        self.assertEqual(rows["볼품없는 긍지"]["curse_to"], "기사의 긍지")  # 팩 기프트도 같은 방식
        self.assertEqual(rows["기사의 긍지"]["curse_from"], "볼품없는 긍지")
        self.assertIn("절망의 시험 부여", rows["볼품없는 긍지"]["effect"])
        self.assertIn("모든 흐트러짐 구간 제거", rows["기사의 긍지"]["effect"])
        self.assertEqual(rows["기사의 긍지"]["kw"][0][0], "절망을 넘어선 자")
        self.assertEqual("새벽 뒤 꿰뚫어 오는 쐐기", rows["기사의 긍지"]["pack"])
        from geodeonbar.stopwatch_assets import asset_path
        self.assertTrue(asset_path("status_icons/절망을 넘어선 자.webp").is_file())
        self.assertEqual(rows["볼품없는 긍지"]["kw"][0][0], "절망의 시험")
        self.assertTrue(asset_path("status_icons/절망의 시험.webp").is_file())


class PackGiftDataTest(unittest.TestCase):
    def test_info_and_catalog(self):
        from geodeonbar import giftcatalog, packgiftdata
        from geodeonbar.repository import PackRepository
        i = packgiftdata.info("롤모델")
        self.assertEqual((i["grade"], i["enh"]), (3, "불가"))
        self.assertEqual(i["kw"][0][0], "본받는 자세")
        self.assertEqual(packgiftdata.info("덕목 - 지(智)")["grade"], 2)  # 한자 괄호가 달라도 같은 기프트
        rows = {r["name"]: r for r in giftcatalog.from_repo(PackRepository(Path(__file__).resolve().parents[1] / "LimbusOverlay"))}
        self.assertGreater(len(rows), 440)
        self.assertEqual(rows["롤모델"]["enh"], "불가")
        self.assertIn("새벽 뒤 꿰뚫어 오는 쐐기", rows["롤모델"]["pack"])
        self.assertIn("침잠 횟수 3", rows["귀신 들린 신발"]["effect"])


class GeneralGiftDataTest(unittest.TestCase):
    def test_general_gifts_have_info(self):
        import pathlib
        from geodeonbar import giftcatalog
        from geodeonbar.repository import PackRepository
        rows = giftcatalog.from_repo(PackRepository(pathlib.Path(__file__).resolve().parent.parent / "LimbusOverlay"))
        by = {r["name"]: r for r in rows}
        r = by["수술용 메스"]
        self.assertEqual((r["grade"], r["enh"]), (1, "가능"))
        self.assertIn("신속", r["effect"])
        self.assertEqual(by["잘려나간 기억"]["enh"], "불가")
        self.assertIn("참격 공격 스킬의 기본 위력 +2", by["잘려나간 기억"]["effect"])
        self.assertTrue(by["어두운 잔영"]["effect"])
        self.assertNotIn("입장권", by)  # 삭제된 기프트는 넣지 않는다
        self.assertEqual(by["통제를 따르세요"]["kind"], "히든")  # 히든 효과는 기존 원문 유지
