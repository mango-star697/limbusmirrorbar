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
            table_name = TABLE[slot][iid]
            self.assertTrue(normalize(table_name).startswith(normalize(name)[:6]), (slot, iid, name, table_name))
            self.assertIn((slot, iid), P.KEYWORDS)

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
