import json
import tempfile
import unittest
from pathlib import Path

from geodeonbar import schema as S

FIX = Path(__file__).parent / "fixtures" / "schema_vectors.json"


class ParityWithOriginalJs(unittest.TestCase):
    """원본 사이트(JS) 계산 결과와 같은 값이 나오는지 (JS 로 미리 뽑아 둔 값과 비교)."""

    @classmethod
    def setUpClass(cls):
        cls.v = json.loads(FIX.read_text(encoding="utf-8"))

    def test_mod_matches(self):
        for d, want in self.v["mod"]:
            self.assertAlmostEqual(S.mod(d), want, places=9, msg=str(d))

    def test_calc_matches(self):
        for t in self.v["calc"]:
            cd = S.Card("x", **t["cd"])
            got = S.calc_one(cd, t["A"], t["Ed"], t["Eo"], t["Md"])
            self.assertAlmostEqual(got["deal"], t["r"]["deal"], places=7, msg=str(t))
            self.assertAlmostEqual(got["take"], t["r"]["take"], places=7, msg=str(t))


class Behavior(unittest.TestCase):
    def test_empty_card_is_zero_effect(self):
        r = S.calc_one(S.Card(), 65, 65, 65, 65)
        self.assertAlmostEqual(r["deal"], 0)
        self.assertAlmostEqual(r["take"], 0)

    def test_hp_only_increases_deal_need(self):
        r = S.calc_one(S.Card(hp=25), 65, 65, 65, 65)
        self.assertAlmostEqual(r["deal"], 25.0)

    def test_rank_ignores_empty_cards_and_hard_has_second(self):
        cards = [S.Card("a", hp=30), S.Card("b", hp=10), S.Card("c"), S.Card("d", hp=20)]
        rs, b, b2 = S.rank(cards, 65, 65, 65, 65, hard=True)
        self.assertEqual((b, b2), (1, 3))
        _, b, b2 = S.rank(cards, 65, 65, 65, 65, hard=False)
        self.assertEqual((b, b2), (1, -1))
        _, b, b2 = S.rank([S.Card(), S.Card()], 65, 65, 65, 65, hard=True)
        self.assertEqual((b, b2), (-1, -1))

    def test_cumulative_adds_floors(self):
        st = S.SchemaState(mode="main")
        st.cards("main", "f1")[0].hp = 10
        st.cards("main", "f2")[1].hp = 20
        segs = S.cumulative(S.MODES[1], st.store["main"], 65, 65, 65, 65)
        self.assertEqual([s[0] for s in segs], ["1층", "2층"])
        self.assertAlmostEqual(segs[0][2], 10.0)
        self.assertAlmostEqual(segs[1][2], 30.0)  # 원본처럼 체력 증가는 더해서 합친다 (10 + 20)
        self.assertAlmostEqual(segs[1][1], 20.0)

    def test_pre_mode_has_no_cumulative(self):
        self.assertEqual(S.cumulative(S.MODES[0], {}, 65, 65, 65, 65), [])

    def test_card_counts(self):
        st = S.SchemaState()
        self.assertEqual(len(st.cards("pre", "normal")), 3)
        self.assertEqual(len(st.cards("pre", "hard")), 4)
        self.assertEqual(len(st.cards("main", "f3")), 3)
        self.assertEqual(len(st.cards("hard", "h2")), 4)

    def test_save_load_roundtrip_and_garbage(self):
        p = Path(tempfile.mkdtemp()) / "s.json"
        st = S.SchemaState(mode="hard")
        st.cards("hard", "h2")[0].n = "테스트"
        st.cards("hard", "h2")[0].hp = 12.5
        st.page["hard"] = "h2"
        st.lv("hard")[2] = 70
        S.save(p, st)
        st2 = S.load(p)
        self.assertEqual(st2.mode, "hard")
        c = st2.cards("hard", "h2")[0]
        self.assertEqual((c.n, c.hp, st2.page["hard"], st2.lv("hard")[2]), ("테스트", 12.5, "h2", 70))
        p.write_text("{broken", encoding="utf-8")
        self.assertEqual(S.load(p).mode, "main")
        p.write_text(json.dumps({"mode": "zzz", "store": {"main": {"f1": [{"hp": "abc", "n": 5}]}}}), encoding="utf-8")
        st3 = S.load(p)
        self.assertEqual(st3.mode, "main")
        self.assertEqual(st3.cards("main", "f1")[0].hp, 0)



class PrefTest(unittest.TestCase):
    def test_tie_prefers_attack_then_final_then_base(self):
        from geodeonbar import schema as S
        mk = lambda n: S.Card(n=n, Ak=3, hp=5)
        cards = [mk("예리 III"), mk("최종 위력 증폭"), mk("기본 위력 증폭")]
        rs, best, second = S.rank(cards, 65, 65, 65, 65, True)
        self.assertEqual((best, second), (0, 1))  # 공격레벨 > 최종 > 기본

    def test_deal_still_wins_over_preference(self):
        from geodeonbar import schema as S
        a = S.Card(n="기본 위력 증폭", Ak=3, hp=2.5)
        b = S.Card(n="예리 III", Ak=3, hp=5)
        rs, best, _ = S.rank([a, b], 65, 65, 65, 65, False)
        self.assertEqual(best, 0)  # 체력이 덜 늘어 딜 손실이 더 작은 쪽이 우선, 이름 우선순위는 동률일 때만


class ParsePowerTest(unittest.TestCase):
    def test_power_to_attack(self):
        from geodeonbar import schemaocr as O
        self.assertEqual(O.parse_body("기본 위력 +1, 공격 레벨\n+1, 최대 체력 +5%,\n가하는 피해량 +5%")["Ak"], 4)
        self.assertEqual(O.parse_body("최종 위력 +1, 최대 체력 +5%")["Ak"], 3)
        self.assertEqual(O.parse_body("수비 스킬 최종 위력 +1")["Ak"], 0)  # 수비 스킬 효과는 다른 것
        self.assertEqual(O.parse_body("합 위력 +1, 최대 체력 +7.5%")["Ak"], 0)
        self.assertEqual(O.parse_body("더하기 코인 위력 +1, 빼기 코인 위력 -1")["Ak"], 0)


if __name__ == "__main__":
    unittest.main()