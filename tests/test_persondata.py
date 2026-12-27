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
