import json
import os
import unittest

from PIL import Image

from geodeonbar import identitycrop as C
from geodeonbar import identityimgs as II
from geodeonbar import identitynames as IN

ROOT = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")


class WindowTests(unittest.TestCase):
    def test_window_is_four_by_five_and_inside(self):
        for cx, cy, z in [(0.0, 0.0, 1.0), (1.0, 1.0, 1.0), (0.5, 0.5, 1.5), (0.9, 0.2, 2.0)]:
            l, t, r, b = C.window(1000, 562, cx, cy, z)
            self.assertGreaterEqual(l, 0)
            self.assertGreaterEqual(t, 0)
            self.assertLessEqual(r, 1000)
            self.assertLessEqual(b, 562)
            self.assertAlmostEqual((r - l) / (b - t), 0.8, delta=0.01)

    def test_zoom_below_one_is_treated_as_one(self):
        self.assertEqual(C.window(1000, 562, 0.5, 0.5, 0.5), C.window(1000, 562, 0.5, 0.5, 1.0))

    def test_zoom_shrinks_window(self):
        a = C.window(1000, 562, 0.5, 0.5, 1.0)
        b = C.window(1000, 562, 0.5, 0.5, 2.0)
        self.assertAlmostEqual((b[3] - b[1]) * 2, a[3] - a[1], delta=2)

    def test_render_size_and_no_distortion(self):
        src = Image.new("RGB", (1000, 562), (10, 20, 30))
        out = C.render(src, {"crop_x": 0.6, "crop_y": 0.5, "zoom": 1.3})
        self.assertEqual(out.size, C.CARD_SIZE)


class DataTests(unittest.TestCase):
    def test_every_entry_has_source_and_values(self):
        with open(os.path.join(ROOT, "identity_crops.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertTrue(data)
        for key, e in data.items():
            self.assertTrue(os.path.exists(os.path.join(ROOT, e["src"])), key)
            self.assertTrue(0 <= e["crop_x"] <= 1 and 0 <= e["crop_y"] <= 1, key)
            self.assertGreaterEqual(e["zoom"], 1.0, key)

    def test_load_uses_crop_data(self):
        name = IN.NAMES["뫼르소"][0]
        im = II.load(4, name)
        self.assertEqual(im.size, C.CARD_SIZE)


if __name__ == "__main__":
    unittest.main()
