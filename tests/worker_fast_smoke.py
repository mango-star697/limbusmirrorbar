"""빨리 닫히는 창 대응: 화면이 크게 바뀌면 쉬는 시간(1.2초)을 기다리지 않고 바로 인식하는지."""
import queue, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image

from geodeonbar import worker as W
from geodeonbar.analyzer import ScreenAnalyzer
from geodeonbar.repository import PackRepository

BASE = Image.new("RGB", (1600, 900), (28, 24, 20))
POPUP = BASE.copy()
POPUP.paste((8, 6, 5), (0, 0, 1600, 900))
POPUP.paste((200, 170, 90), (480, 200, 1120, 700))


class Frame:
    def __init__(self, image):
        self.image, self.left, self.top, self.width, self.height, self.source = image, 0, 0, 1600, 900, "fake"


class Grabber:
    popup_at = None

    def grab(self):
        return Frame(POPUP.copy() if self.popup_at and time.time() >= self.popup_at else BASE.copy())

    def close(self):
        pass


class Ocr:
    def recognize(self, img):
        return ""


calls = []
orig = ScreenAnalyzer.analyze_frame


def spy(self, img):
    calls.append((time.time(), img.getpixel((800, 450))))
    return orig(self, img)


ScreenAnalyzer.analyze_frame = spy
g = Grabber()
w = W.Worker(PackRepository(ROOT / "LimbusOverlay"), lambda: Ocr(), lambda: g, queue.Queue(), interval=1.2)
w.start()
time.sleep(1.4)  # 첫 인식이 끝나고 쉬는 중
g.popup_at = time.time() + 0.1
t_popup = g.popup_at
time.sleep(1.5)
w.stop()
w.join(2)
after = [t for t, px in calls if px[0] > 150]  # 팝업이 찍힌 프레임
assert after, "팝업 화면이 인식되지 않았다"
delay = after[0] - t_popup
print(f"팝업이 뜬 뒤 {delay:.2f}초 만에 인식 (쉬는 시간 1.2초)")
assert delay < 1.0, delay  # 훑기가 없으면 앞 인식에서 1.2초를 더 기다려야 해서 1.3초쯤 걸린다
print("worker fast ok")
