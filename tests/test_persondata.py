import unittest

from geodeonbar import persondata as P
from geodeonbar.identityids import TABLE
from geodeonbar.repository import normalize


class PersonDataTest(unittest.TestCase):
    def test_bullet_filter_counts(self):
        ids = P.members("탄환 획득·소모")
        self.assertEqual(len(ids), 14)
        self.assertEqual(len(set(ids)), 14)
        self.assertEqual(len({s for s, _ in ids}), 10)  # 수감자 10명
        groups = P.by_sinner("탄환 획득·소모")
        self.assertEqual([g[1] for g in groups][:3], ["이상", "료슈", "뫼르소"])
        self.assertEqual(sum(len(g[2]) for g in groups), 14)

    def test_ids_match_identity_table(self):
        for (slot, iid), name in P.NAMES.items():
            if (slot, iid) in P.UNVERIFIED_ID:
                continue
            table_name = TABLE[slot][iid]
            self.assertTrue(normalize(table_name).startswith(normalize(name)[:6]), (slot, iid, name, table_name))
            self.assertTrue(P.base_keywords((slot, iid)) or (slot, iid) in P.CONDITIONAL, (slot, iid))

    def test_same_name_different_sinner(self):
        a, b = (4, 6), (8, 4)
        self.assertEqual(P.NAMES[a], P.NAMES[b])
        self.assertNotEqual(P.KEYWORDS[a], P.KEYWORDS[b])
        self.assertEqual(P.KEYWORDS[a], ("진동", "파열", "호흡"))
        self.assertEqual(P.KEYWORDS[b], ("진동", "파열"))

    def test_names_kept_verbatim(self):
        names = set(P.NAMES.values())
        for n in ("로보토미 E.G.O::엄숙한 애도", "로보토미 E.G.O::잔향·외로움", "동부 엄지 카포 IIII"):
            self.assertIn(n, names)

    def test_gift_condition_is_separate_from_gift_keyword(self):
        self.assertEqual(P.condition_of_gift("데스페라도"), "탄환 획득·소모")
        self.assertIsNone(P.condition_of_gift("롤모델"))

    def test_mourning_conditional(self):
        pid = (1, 10)
        self.assertEqual(P.KEYWORDS[pid], ("침잠",))
        self.assertEqual(P.conditional_status(pid), {"진동": "unknown"})  # 장착 정보를 모르면 조건 확인 필요
        self.assertEqual(P.keywords_of(pid), ["침잠"])
        self.assertEqual(P.keywords_of(pid, {"엄숙한 애도": 2}), ["침잠", "진동"])
        self.assertEqual(P.keywords_of(pid, {"엄숙한 애도": 1}), ["침잠"])
        # 조건까지 채워도 인원은 1명
        self.assertEqual(P.count_members("탄환 획득·소모", [pid])[0], 1)
        n, unknown = P.count_members("탄환 획득·소모", [pid, (4, 6), (4, 6)])
        self.assertEqual((n, unknown), (3, [pid]))


if __name__ == "__main__":
    unittest.main()


class GeomuTest(unittest.TestCase):
    pid = (5, 8)

    def test_data(self):
        self.assertEqual(P.NAMES[self.pid], "검계 우두머리")
        self.assertEqual(P.KEYWORDS[self.pid], ("호흡",))
        self.assertEqual(len(P.members("탄환 획득·소모")), 14)  # 탄환 목록은 그대로
        self.assertNotIn(self.pid, P.members("탄환 획득·소모"))
        self.assertIn(self.pid, P.members("출혈"))
        self.assertTrue(TABLE[5][8].startswith("검계 우두머리"))

    def test_keyword_judgement(self):
        ego = "착영휘도[着影揮刀]"
        self.assertEqual(P.has_keyword(self.pid, "호흡"), "yes")
        self.assertEqual(P.has_keyword(self.pid, "출혈"), "unknown")  # 장착 정보를 읽을 수 없다
        self.assertEqual(P.has_keyword(self.pid, "출혈", {}), "no")  # 미장착
        self.assertEqual(P.has_keyword(self.pid, "출혈", {ego: 1}), "no")
        self.assertEqual(P.has_keyword(self.pid, "출혈", {ego: 2}), "yes")
        self.assertEqual(P.has_keyword(self.pid, "호흡", {ego: 2}), "yes")  # 호흡은 그대로
        self.assertEqual(P.has_keyword(self.pid, "출혈", {"착영휘도": 3}), "yes")  # 한자 표기 없이도 같은 E.G.O
        self.assertEqual(P.keywords_of(self.pid, {ego: 2}), ["호흡", "출혈"])
        self.assertEqual(P.count_keyword("출혈", [self.pid], lambda p: {ego: 2}), (1, []))
        self.assertEqual(P.count_keyword("출혈", [self.pid], lambda p: {ego: 1}), (0, []))
        self.assertEqual(P.count_keyword("출혈", [self.pid], lambda p: None), (0, [self.pid]))
        self.assertEqual(P.count_keyword("호흡", [self.pid], lambda p: None), (1, []))


class KeywordListTest(unittest.TestCase):
    def test_counts(self):
        burn, bleed = P.members("화상"), P.members("출혈")
        self.assertEqual((len(burn), len({s for s, _ in burn})), (29, 12))
        self.assertEqual((len(bleed), len({s for s, _ in bleed})), (58, 12))
        for lst in (burn, bleed):
            self.assertEqual(len(set(lst)), len(lst))
        per = lambda ids: [sum(1 for s, _ in ids if s == no) for no in range(1, 13)]
        self.assertEqual(per(burn), [1, 2, 1, 2, 3, 2, 3, 3, 2, 4, 2, 4])
        self.assertEqual(per(bleed), [3, 4, 4, 5, 7, 5, 6, 5, 5, 5, 3, 6])
        self.assertEqual(len(P.members("탄환 획득·소모")), 14)  # 탄환 목록은 그대로

    def test_ids_exist_in_table(self):
        for pid, name in P.NAMES.items():
            if pid in P.UNVERIFIED_ID:
                continue
            slot, iid = pid
            self.assertIn(iid, TABLE[slot], (pid, name))

    def test_same_name_split_by_sinner(self):
        a, b = P.find_by_name(2, "새벽 사무소 해결사"), P.find_by_name(10, "새벽 사무소 해결사")
        self.assertEqual((len(a), len(b)), (1, 1))
        self.assertNotEqual(a[0], b[0])
        burn = P.members("화상")
        self.assertIn(a[0], burn)
        self.assertIn(b[0], burn)
        self.assertEqual(P.find_by_name(4, "새벽 사무소 해결사"), [])  # 수감자까지 맞아야 한다
        self.assertEqual(len(P.find_by_name(3, "중지 작은 아우")), 1)
        self.assertNotEqual(P.find_by_name(3, "중지 작은 아우"), P.find_by_name(5, "중지 작은 아우"))

    def test_one_entry_many_conditions(self):
        kapo = (5, 12)
        self.assertIn(kapo, P.members("화상"))
        self.assertIn(kapo, P.members("탄환 획득·소모"))
        self.assertEqual(P.base_keywords(kapo), ["화상", "진동"])
        pq = P.find_by_name(8, "피쿼드호 선장")[0]  # 화상과 출혈 양쪽
        self.assertIn(pq, P.members("화상"))
        self.assertIn(pq, P.members("출혈"))
        self.assertEqual(P.base_keywords(pq), ["화상", "출혈", "호흡"])  # 호흡 목록에도 있다
        buseon = (12, 7)  # 출혈 + 탄환
        self.assertIn(buseon, P.members("출혈"))
        self.assertIn(buseon, P.members("탄환 획득·소모"))
        self.assertEqual(len([n for n in P.NAMES.values() if n == "쌍갈고리 해적단 부선장"]), 1)

    def test_names_verbatim(self):
        names = set(P.NAMES.values())
        for n in ("N사 E.G.O::경멸, 경외", "로보토미 E.G.O::적안·참회", "료.고.파. 주방장", "료.고.파. 조수",
                  "로보토미 E.G.O::호넷【변조】", "오트쿠튀르::르루주 B2F 타래둥지"):
            self.assertIn(n, names)
        self.assertNotIn("로보토미 E.G.O::호넷", names)  # 【변조】 를 빼거나 두 표기를 합치지 않는다
        self.assertEqual(P.UNVERIFIED_ID, set())
        self.assertEqual(TABLE[8][17], "오트쿠튀르:: 르누아르 B2F 염색실")
        self.assertIn((8, 17), P.members("진동"))
        self.assertIn((8, 17), P.members("충전"))
        self.assertEqual((TABLE[3][16], TABLE[10][17]), ("쐐기 사무소 해결사", "쐐기 사무소 해결사"))
        self.assertEqual(P.NAMES[(1, 13)], "N사 E.G.O::흉탄")
        self.assertIn((6, 16), P.members("화상"))
        self.assertEqual(TABLE[6][16], "동부 섕크 협회 3과")

    def test_old_keywords_consistent_with_lists(self):
        for kw in ("화상", "출혈"):
            for pid, kws in P.KEYWORDS.items():
                if kw in kws:
                    self.assertIn(pid, P.members(kw), (kw, pid))

    def test_bleed_conditional_still_listed(self):
        g = (5, 8)
        self.assertIn(g, P.members("출혈"))
        self.assertNotIn("출혈", P.base_keywords(g))
        self.assertEqual(P.has_keyword(g, "출혈"), "unknown")


class VibrationSinkingTest(unittest.TestCase):
    def per(self, ids):
        return [sum(1 for s, _ in ids if s == no) for no in range(1, 13)]

    def test_counts(self):
        vib, sink = P.members("진동"), P.members("침잠")
        self.assertEqual((len(vib), len(set(vib))), (47, 47))
        self.assertEqual((len(sink), len(set(sink))), (32, 32))
        self.assertEqual(self.per(vib), [5, 2, 4, 5, 3, 2, 3, 7, 4, 5, 4, 3])
        self.assertEqual(self.per(sink), [5, 2, 3, 1, 2, 3, 2, 4, 4, 1, 3, 2])
        self.assertEqual(len(P.members("탄환 획득·소모")), 14)
        self.assertEqual((len(P.members("화상")), len(P.members("출혈"))), (29, 58))

    def test_one_id_two_judgements(self):
        for pid in (P.find_by_name(1, "개화 E.G.O::동백")[0], (1, 10), (4, 14), (11, 14)):
            self.assertIn(pid, P.members("침잠"))
        both = [p for p in P.members("진동") if p in P.members("침잠")]
        self.assertIn((4, 14), both)
        self.assertIn((11, 14), both)
        self.assertIn((1, 10), both)
        self.assertEqual(len(P.NAMES), len(set(P.NAMES)))

    def test_spaced_middle_dot_is_same_persona(self):
        self.assertEqual(len([n for n in P.NAMES.values() if "잔향" in n]), 1)
        self.assertEqual(P.find_by_name(4, "로보토미 E.G.O::잔향·외로움"), [(4, 14)])
        self.assertEqual(P.base_keywords((4, 14)), ["진동", "침잠"])

    def test_mourning_vibration_conditional(self):
        pid = (1, 10)
        self.assertEqual(P.base_keywords(pid), ["침잠"])  # 진동은 기본이 아니다
        self.assertEqual(P.has_keyword(pid, "침잠"), "yes")
        self.assertEqual(P.has_keyword(pid, "진동", {"엄숙한 애도": 1}), "no")
        self.assertEqual(P.has_keyword(pid, "진동", {"엄숙한 애도": 2}), "yes")
        self.assertEqual(P.has_keyword(pid, "진동"), "unknown")
        self.assertIn(pid, P.members("탄환 획득·소모"))  # 해석 단계와 관계없이 탄환 사용

    def test_same_name_per_sinner(self):
        a, b = P.find_by_name(8, "어금니 보트 센터 해결사")[0], P.find_by_name(10, "어금니 보트 센터 해결사")[0]
        self.assertNotEqual(a, b)
        self.assertIn(a, P.members("진동"))
        self.assertIn(b, P.members("진동"))
        self.assertIn(a, P.members("침잠"))
        self.assertNotIn(b, P.members("침잠"))
        self.assertNotEqual(P.find_by_name(1, "LCB 수감자"), P.find_by_name(6, "LCB 수감자"))

    def test_consistency_with_base_keywords(self):
        for kw in P.KEYWORD_CONDITIONS:
            for pid, kws in P.KEYWORDS.items():
                if kw in kws:
                    self.assertIn(pid, P.members(kw), (kw, pid))


class BurstTest(unittest.TestCase):
    def test_burst_list(self):
        m = P.members("파열")
        self.assertEqual((len(m), len(set(m))), (52, 52))
        self.assertEqual([sum(1 for s, _ in m if s == no) for no in range(1, 13)], [5, 3, 4, 4, 5, 5, 5, 3, 3, 5, 4, 6])
        for pid in m:
            self.assertIn(pid, P.NAMES)
        self.assertEqual(P.NAMES[(1, 16)], "LCE E.G.O::차원찢개")
        self.assertEqual(P.NAMES[P.find_by_name(10, "취수야객")[0]], "취수야객")
        self.assertEqual(len(P.find_by_name(4, "LCCB 대리")), 1)  # 료슈 · 이스마엘 대리는 수감자별로 따로


class BreathChargeTest(unittest.TestCase):
    def per(self, ids):
        return [sum(1 for s, _ in ids if s == no) for no in range(1, 13)]

    def test_counts(self):
        br, ch = P.members("호흡"), P.members("충전")
        self.assertEqual((len(br), len(set(br)), len(ch), len(set(ch))), (47, 47, 35, 35))
        self.assertEqual(self.per(br), [4, 4, 5, 5, 3, 4, 3, 5, 3, 6, 3, 2])
        self.assertEqual(self.per(ch), [3, 3, 3, 3, 3, 4, 4, 3, 4, 1, 1, 3])
        self.assertEqual([len(P.members(k)) for k in ("화상", "출혈", "진동", "침잠")], [29, 58, 47, 32])
        self.assertEqual(len(P.members("탄환 획득·소모")), 14)

    def test_geomu_leader_is_breath_regardless_of_ego(self):
        pid = (5, 8)
        self.assertIn(pid, P.members("호흡"))
        for eq in (None, {}, {"착영휘도[着影揮刀]": 1}, {"착영휘도[着影揮刀]": 2}):
            self.assertEqual(P.has_keyword(pid, "호흡", eq), "yes")

    def test_same_name_per_sinner(self):
        a, b = P.find_by_name(2, "검계 살수")[0], P.find_by_name(10, "검계 살수")[0]
        self.assertNotEqual(a, b)
        self.assertIn(a, P.members("호흡"))
        self.assertIn(b, P.members("호흡"))
        self.assertEqual(len(P.find_by_name(8, "R사 제 4무리 순록팀")), 1)
        for no in (6, 8, 9):  # 순록팀: 홍루 · 이스마엘 · 로쟈 각각 충전
            self.assertIn(P.find_by_name(no, "R사 제 4무리 순록팀")[0], P.members("충전"))

    def test_multi_keyword_entries(self):
        pid = P.find_by_name(5, "장미스패너 공방 해결사")[0]
        self.assertIn(pid, P.members("진동"))
        self.assertIn(pid, P.members("충전"))
        self.assertEqual(P.base_keywords((1, 17)), ["진동", "충전"])
        self.assertEqual(P.base_keywords((4, 6)), ["진동", "파열", "호흡"])

    def test_names_verbatim(self):
        names = set(P.NAMES.values())
        for n in ("LCE E.G.O::AEDD", "W사 3등급 정리 요원 팀장", "취수야객", "W사 4등급 정리 요원 - CCA"):
            self.assertIn(n, names)
