"""편성 확인 화면 -> 사라짐 -> 스톱워치 자동 시작 -> 탐사 완료 화면 -> 자동 정지까지 실제 워커 루프로 확인. 실행: xvfb-run -a python tests/ui_autostart_smoke.py"""
import shutil, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))

from PIL import Image
from geodeonbar.capture import Frame
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings
from geodeonbar.ui import App
import geodeonbar.worker as _W; _W.EARLY_END_IGNORE = 0.0  # 이 시험은 시작 직후 종료 화면을 쓴다 (실제로는 150초 안의 종료는 무시)
from test_startscreen import ROI_POS, end_frames, make_frame

START = make_frame("start_roi.webp", ROI_POS, (1920, 1080))
BLANK = Image.new("RGB", (1920, 1080), (14, 12, 10))
END = end_frames()[1].resize((1920, 1080), Image.LANCZOS)

class Ocr:
    def recognize(self, img): return ""

class Grab:
    mode = "map"
    def __init__(self): self.i = 0; self.seq = [START] * 3 + [BLANK] * 6 + [END] * 400
    def grab(self):
        img = self.seq[min(self.i, len(self.seq) - 1)]; self.i += 1
        return Frame(img, 0, 0, 1920, 1080)
    def close(self): pass

tmp = Path(tempfile.mkdtemp()); data = tmp / "LimbusOverlay"
shutil.copytree(ROOT / "LimbusOverlay", data)
settings = Settings.load(data); settings.interval = 0.5
g = Grab()
app = App(PackRepository(data), settings, lambda: Ocr(), lambda: g, tmp / "diag")
app.worker.interval = 0.2
assert app.stopwatch.sw.state == "idle"
state = {}
def check():
    st = app.stopwatch
    if not st.log.records and st.sw.state != "stopped" and state.get("tries", 0) < 60:
        state["tries"] = state.get("tries", 0) + 1
        if st.sw.running:
            state["started"] = True
        app.root.after(500, check)
        return
    state["rec"] = st.log.last_rec
    state["info"] = app.info_var.get()
    app.close()
app.root.after(1000, check)
app.run()
print(state)
assert state.get("started"), "시작이 자동으로 켜져야 한다"
assert state["rec"] and state["rec"]["src"] == "auto", state
assert "자동으로 멈추고 새 판을 자동으로 시작" in state["info"], state
print("autostart+autostop ok")
