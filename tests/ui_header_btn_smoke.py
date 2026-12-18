"""제목 줄의 '기프트 도감' 버튼 스모크 (xvfb-run -a python tests/ui_header_btn_smoke.py)"""
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar.capture import Frame
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings
from geodeonbar.ui import App

tmp = Path(tempfile.mkdtemp())
data = tmp / "LimbusOverlay"
shutil.copytree(ROOT / "LimbusOverlay", data)


class Ocr:
    def recognize(self, img):
        return ""


class Grab:
    mode = "map"

    def grab(self):
        return Frame(Image.new("RGB", (1920, 1080), (30, 30, 30)), 0, 0, 1920, 1080)

    def close(self):
        pass


app = App(PackRepository(data), Settings.load(data), lambda: Ocr(), lambda: Grab(), tmp / "diag")
app.root.update()
btn = app.header._btn
assert btn is not None and btn.text == "기프트 도감" and btn.icon == "book"
assert btn.winfo_width() > 60  # 아이콘 + 글자가 들어갈 만큼
btn.event_generate("<ButtonPress-1>", x=5, y=5)
btn.event_generate("<ButtonRelease-1>", x=5, y=5)
app.root.update()
w = getattr(app, "_synth_win", None)
assert w is not None and w.alive() and w.win.title() == "기프트 도감"
w.close()
app.root.destroy()
print("header button ok")
