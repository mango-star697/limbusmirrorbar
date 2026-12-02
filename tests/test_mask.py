"""캡처에 같이 찍힌 우리 오버레이를 인식에서 가리는 동작 테스트."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image

from geodeonbar.capture import Frame, mask_overlay
from geodeonbar.settings import Settings


def white_frame(w, h, left=0, top=0, img_w=None):
    iw = img_w or w
    ih = round(h * iw / w)
    return Frame(Image.new("RGB", (iw, ih), (255, 255, 255)), left, top, w, h, True, "test")


class MaskTests(unittest.TestCase):
    def test_masks_only_overlay_area(self):
        f = white_frame(1600, 900, left=100, top=50)
        mask_overlay(f, (100, 50 + 225, 200, 100))  # 게임 영역 좌측 벽, 25% 지점
        self.assertEqual(f.image.getpixel((10, 230)), (0, 0, 0))
        self.assertEqual(f.image.getpixel((210, 230)), (255, 255, 255))
        self.assertEqual(f.image.getpixel((10, 400)), (255, 255, 255))

    def test_scaled_frame(self):
        f = white_frame(2000, 1000, img_w=1000)  # 절반으로 축소된 프레임
        mask_overlay(f, (0, 200, 400, 200))
        self.assertEqual(f.image.getpixel((100, 150)), (0, 0, 0))
        self.assertEqual(f.image.getpixel((300, 150)), (255, 255, 255))

    def test_outside_is_noop(self):
        f = white_frame(800, 450)
        mask_overlay(f, (5000, 5000, 100, 100))
        self.assertEqual(f.image.getpixel((10, 10)), (255, 255, 255))

    def test_overlay_is_not_excluded_from_capture(self):
        """오버레이는 항상 녹화·스크린샷에 같이 찍힌다 (캡처 제외 설정은 없다)."""
        self.assertFalse(hasattr(Settings(), "show_in_capture"))


if __name__ == "__main__":
    unittest.main()
