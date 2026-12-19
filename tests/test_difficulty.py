"""테마팩 선택 화면 위쪽의 HARD / NORMAL 표시로 난이도를 읽는다 (HARD: 금색 제목 + 주황 막대, NORMAL: 파란 제목 + 노랑 막대)."""
import pathlib, sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageDraw
from geodeonbar.analyzer import read_difficulty
from geodeonbar.layout import pack_select_title


def frame(title, bar, w=1357, h=760):
    im = Image.new("RGB", (w, h), (10, 12, 30))
    d = ImageDraw.Draw(im)
    r = pack_select_title(w, h)
    d.rectangle((r.left + 60, r.top + 15, r.right - 60, r.bottom - 25), fill=title)  # 제목 글자 자리
    cx = w / 2
    d.rectangle((cx - 0.15 * h, 0.216 * h, cx + 0.15 * h, 0.232 * h), fill=bar)       # 막대
    return im


class Difficulty(unittest.TestCase):
    def test_hard(self):
        self.assertEqual(read_difficulty(frame((239, 191, 4), (181, 53, 4))), "hard")

    def test_normal(self):
        self.assertEqual(read_difficulty(frame((72, 121, 225), (178, 157, 36))), "normal")

    def test_unknown_on_plain_screen(self):
        self.assertIsNone(read_difficulty(Image.new("RGB", (1357, 760), (20, 20, 20))))


if __name__ == "__main__":
    unittest.main()
