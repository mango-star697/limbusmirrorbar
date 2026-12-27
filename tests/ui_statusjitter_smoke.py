"""상태 글이 바뀌어도 창 높이가 흔들리지 않는지 (xvfb-run -a python tests/ui_statusjitter_smoke.py)"""
import pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
app = ui.App(PackRepository(ROOT / "LimbusOverlay"), Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
app.root.update()
short = "화면 대기 중  |  ?층 · 고유 기프트 없음 (보유 0개)"
long = "화면 대기 중  |  ?층 · 탐식의 재림 구멍이 아주 긴 팩 이름이 들어간 경우 (보유 12개)"
msgs = [short, long, short, long]
heights = []
for i in range(8):
    app._set_status(msgs[i % 4])
    app.info_var.set("" if i % 2 else "진단 저장: F:\\거던바\\diagnostics")
    app.root.update()
    heights.append(app.root.winfo_height())
# 처음 한두 번 커질 수는 있어도, 한 번 커진 뒤에는 줄어들지 않아야 한다
assert heights == sorted(heights), heights
assert len(set(heights[4:])) == 1, heights
print("status jitter ok", heights)
