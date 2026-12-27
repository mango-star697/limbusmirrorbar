import unittest
from PIL import Image, ImageChops
from geodeonbar import overlay_render as R


def _bbox(img):
    return ImageChops.difference(img, Image.new("RGB", img.size, R.KEY)).getbbox()


class RecoMarksTest(unittest.TestCase):
    def test_tab_does_not_scale_with_card(self):
        a = R.render_reco_marks((1357, 760), [(358, 195, 551, 550)])
        b = R.render_reco_marks((1357, 760), [(358, 195, 551, 550), (808, 195, 1000, 700)])
        self.assertEqual(a.crop((340, 150, 450, 200)).tobytes(), b.crop((340, 150, 450, 200)).tobytes())
        self.assertGreater(_bbox(a.crop((340, 150, 450, 195)))[1], 10)

    def test_all_same_shape_and_corners_on_card_edge(self):
        im = R.render_reco_marks((1357, 760), [(358, 195, 551, 550), (808, 195, 1001, 550)])
        self.assertEqual(im.crop((350, 160, 430, 200)).tobytes(), im.crop((800, 160, 880, 200)).tobytes())
        self.assertEqual(im.getpixel((358, 195)), R.BRASS)
        self.assertEqual(im.getpixel((550, 549)), R.BRASS)
        self.assertEqual(im.getpixel((450, 400)), R.KEY)  # 카드 안쪽은 비워 둔다

    def test_scales_with_screen_height(self):
        small = R.render_reco_marks((678, 380), [(179, 97, 275, 275)])
        big = R.render_reco_marks((1357, 760), [(358, 195, 551, 550)])
        self.assertLess(_bbox(small)[2] - _bbox(small)[0], _bbox(big)[2] - _bbox(big)[0])


if __name__ == "__main__":
    unittest.main()
