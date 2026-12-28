import pathlib
import unittest

from geodeonbar import packsearch as S
from geodeonbar.repository import PackRepository

ROOT = pathlib.Path(__file__).resolve().parent.parent


class PackSearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packs = PackRepository(ROOT / "LimbusOverlay").packs

    def names(self, q):
        return [p.pack_name for p in S.search(self.packs, q)]

    def test_chosung_first(self):
        self.assertEqual(self.names("ㅇㄴㄹ")[0], "억눌린 분노")
        self.assertEqual(self.names("ㅎㅅㅊㅋ"), ["헬스치킨"])
        self.assertEqual(self.names("ㅈㅊㅌㅊ"), ["절차탁춘", "절차탁춘 BokGak"])

    def test_abbreviation(self):
        self.assertEqual(self.names("워살"), ["워프특급 살인사건", "워프특급 살인사건 BokGak"])
        self.assertEqual(self.names("헬치"), ["헬스치킨"])
        self.assertEqual(self.names("시살시"), ["시간살인시간", "시간살인시간 BokGak"])
        self.assertEqual(self.names("절차"), ["절차탁춘", "절차탁춘 BokGak"])
        self.assertEqual(self.names("정기"), ["LCB 정기검진", "LCB 정기검진 BokGak"])

    def test_chosung_abbreviation_includes_time_kill_time(self):
        got = self.names("ㅅㅅㅅ")
        self.assertIn("시간살인시간", got)
        self.assertIn("시간살인시간 BokGak", got)

    def test_number(self):
        self.assertEqual(self.names("5"), ["5호선"])
        self.assertEqual(self.names("6호선"), ["6호선 - 애증", "6호선 - 회상", "6호선 - 염오"])

    def test_bokgak_word(self):
        self.assertEqual(self.names("시살시 복각"), ["시간살인시간 BokGak"])
        self.assertTrue(all("BokGak" in n for n in self.names("복각")))
        self.assertIn("절차탁춘 BokGak", self.names("복각"))

    def test_mixed_and_composing(self):
        self.assertEqual(self.names("워ㅅ"), ["워프특급 살인사건", "워프특급 살인사건 BokGak"])
        self.assertEqual(self.names("시ㅅㅅ"), ["시간살인시간", "시간살인시간 BokGak"])

    def test_chapter_packs(self):
        for q in ("1장", "1장팩", "1장 팩"):
            self.assertEqual(self.names(q), ["속하지 못하는"], q)
        self.assertEqual(self.names("5장팩"), ["악으로 규정되는"])
        self.assertEqual(self.names("9장"), ["끊어지지 않는"])
        self.assertEqual(self.names("10장"), [])
        self.assertEqual(self.names("5"), ["5호선"])  # 숫자만 치면 장 팩이 끼지 않는다

    def test_loose_match_dropped_when_exact_exists(self):
        self.assertEqual(self.names("ㅇㅁㄷ"), ["우.미.다", "우.미.다 게.판"])
        self.assertEqual(self.names("게판"), ["우.미.다 게.판"])
        self.assertEqual(self.names("육참"), ["육참골단", "육참골단 BokGak"])

    def test_empty_and_none(self):
        self.assertEqual(len(S.search(self.packs, "")), len(self.packs))
        self.assertEqual(len(S.search(self.packs, "   ")), len(self.packs))
        self.assertEqual(self.names("ㅋㅋㅋㅋㅋㅋㅋ"), [])

    def test_exact_before_loose(self):
        got = self.names("시간살인시간")
        self.assertEqual(got[:2], ["시간살인시간", "시간살인시간 BokGak"])

    def test_chosung_not_normalized_away(self):
        self.assertEqual(S.norm("ㅇㄴㄹ"), "ㅇㄴㄹ")
        self.assertEqual(S.norm("6호선 - 애증"), "6호선애증")


if __name__ == "__main__":
    unittest.main()
