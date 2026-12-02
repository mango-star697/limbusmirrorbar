"""Xvfb 에서 도는 UI 스모크 테스트 (가짜 OCR/캡처). 실행: xvfb-run -a python tests/ui_smoke.py"""
import sys, tempfile, time, shutil
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from geodeonbar.capture import Frame
from geodeonbar.layout import compute_ocr_rois
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings
from geodeonbar.ui import App

tmp = Path(tempfile.mkdtemp())
data = tmp / "LimbusOverlay"
shutil.copytree(ROOT / "LimbusOverlay", data)
repo = PackRepository(data)
settings = Settings.load(data)
settings.interval = 0.5

MAP = compute_ocr_rois(1920, 1080).map_floor_pack
MAP_SIZE = (MAP.width, MAP.height)

class FakeOcr:
    def recognize(self, img):
        return "5층 탐사 중\n공장 자동화" if img.size == MAP_SIZE else ""

class FakeGrabber:
    mode = "map"
    def grab(self):
        return Frame(Image.new("RGB", (1920, 1080), (30, 30, 30)), 100, 50, 1920, 1080)
    def close(self): pass

grab = FakeGrabber()
app = App(repo, settings, lambda: FakeOcr(), lambda: grab, tmp / "diag")
log = []

def at(ms, fn):
    app.root.after(ms, fn)

def check_overlay():
    w = app.overlay.win
    log.append(("overlay_visible", app.overlay.visible))
    log.append(("geometry", w.winfo_geometry() if w else None))
    log.append(("status", app.status_var.get()))
    log.append(("last_pack", app.last_action.pack.pack_name if app.last_action and app.last_action.pack else None))

def press_diag():
    app.worker.command("diagnose")

def press_sync():
    app._sync()

def press_reset():
    app.worker.command("reset")

def final():
    log.append(("after_reset_visible", app.overlay.visible))
    log.append(("info", app.info_var.get()))
    log.append(("diag_files", sorted(p.name for p in (tmp / "diag").glob("*"))))
    app.close()

at(2500, check_overlay)
at(2600, press_diag)
at(2700, press_sync)
at(6000, press_reset)
at(7000, final)
app.run()
for k, v in log:
    print(k, "=", v)
