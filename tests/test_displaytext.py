import unittest

from geodeonbar import displaytext as D


class DisplayTextTest(unittest.TestCase):
    def test_status_split(self):
        p = D.split_status("화면 대기 중  |  ?층 · 고유 기프트 없음 (보유 0개)")
        self.assertEqual((p.floor, p.main, p.sub), ("?층", "화면 대기 중", "고유 기프트 없음 (보유 0개)"))
        p = D.split_status("화면 대기 중  |  5층 · 뽕.황 (보유 2개)")
        self.assertEqual((p.floor, p.main, p.sub), ("5층", "화면 대기 중", "뽕.황 (보유 2개)"))  # 게임 이름의 . 는 그대로
        p = D.split_status("3층 · 뽕.황 (탐사 현황)  |  3층 · 뽕.황 (보유 0개)")
        self.assertNotIn("·", p.main)
        self.assertEqual(p.sub, "뽕.황 (보유 0개)")
        p = D.split_status("시작하는 중…")
        self.assertEqual((p.floor, p.main, p.sub), ("", "시작하는 중…", ""))

    def test_progress_and_tidy(self):
        self.assertEqual(D.progress("받는 중", 41, 50), "받는 중 82%")
        self.assertEqual(D.tidy("화면 인식 · 글자 못 읽음"), "화면 인식 글자 못 읽음")
        self.assertEqual(D.tidy("E.G.O 기프트 + 뽕.황"), "E.G.O 기프트 + 뽕.황")  # 정식 표기와 + 는 그대로


if __name__ == "__main__":
    unittest.main()
