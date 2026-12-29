import queue
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from geodeonbar import schemaocr as O
from geodeonbar.worker import Worker

TILES = Image.open(Path(__file__).parent / "fixtures" / "badges_1_2_2_1.webp")


def screen(n, w=1707, h=995):
    """실제 배지 그림을 카드 위치에 붙여서 고난 화면 모양을 만든다."""
    img = Image.new("RGB", (w, h), (20, 10, 10))
    s = h / O.REF_H
    for i, left in enumerate(O.card_lefts(n)):
        x1, x2, y1, y2 = O.BADGE
        x = round(w / 2 + (left + x1 - O.REF_CX) * s)
        tile = TILES.crop((78 * (i % 4), 0, 78 * (i % 4 + 1), 33))
        img.paste(tile.resize((round(78 * s), round(33 * s))), (x, round(y1 * s)))
    return img


class DetectTest(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(O.detect_card_count(screen(4)), 4)
        self.assertEqual(O.detect_card_count(screen(3)), 3)
        self.assertEqual(O.detect_card_count(screen(4, 1280, 720)), 4)
        self.assertEqual(O.detect_card_count(Image.new("RGB", (1707, 995))), 0)

    def test_other_screens(self):
        fx = Path(__file__).parent / "fixtures"
        for name in ("end_screen.webp", "victory_screen.jpg", "cards_negative.webp"):
            self.assertEqual(O.detect_card_count(Image.open(fx / name).convert("RGB")), 0, name)


class WatchTest(unittest.TestCase):
    def make(self):
        w = SimpleNamespace(out_q=queue.Queue(), _schema_hits=0, _schema_absent=0, _schema_done=False,
                            _post=lambda *a, **k: None)
        an = SimpleNamespace(ocr=SimpleNamespace(recognize=lambda im: "방어 레벨 +3, 최대 체력 +7.5%"))
        return w, an

    def test_reads_once_per_screen(self):
        w, an = self.make()
        img = screen(4)
        for _ in range(5):
            Worker._watch_schema(w, img, 3, an)
        self.assertEqual(w.out_q.qsize(), 1)  # 두 번 연속 보인 뒤 한 번만
        rows, n, hint, auto = w.out_q.get().payload
        self.assertEqual((n, hint, auto), (4, 3, True))
        self.assertEqual(rows[0].name, "강인함 IV")  # 층 3 -> 표 4층 목록
        blank = Image.new("RGB", (1707, 995))
        for _ in range(2):
            Worker._watch_schema(w, blank, 3, an)
        for _ in range(2):
            Worker._watch_schema(w, img, 3, an)
        self.assertEqual(w.out_q.qsize(), 1)  # 화면이 사라졌다 다시 뜨면 또 읽는다

    def test_single_frame_is_ignored(self):
        w, an = self.make()
        Worker._watch_schema(w, screen(3), 2, an)
        self.assertEqual(w.out_q.qsize(), 0)


class RefitTest(unittest.TestCase):
    def test_refit_other_floor(self):
        from geodeonbar.schemaocr import ReadCard, refit
        r = ReadCard(L=1, Df=3, hp=7.5)
        r.raw = dict(Ak=0, Df=3, hp=7.5, tk=0, dm=0)
        r.name, r.snapped = "강인함 IV", 1
        out = refit([r], 5)  # 5층 목록에는 같은 값이 없다 -> 맞추지 않고 읽은 값 그대로
        self.assertEqual((out[0].name, out[0].snapped, out[0].Df, out[0].hp), ("", 0, 3.0, 7.5))
        out = refit([r], 4)
        self.assertEqual((out[0].name, out[0].snapped), ("강인함 IV", 1))


if __name__ == "__main__":
    unittest.main()
