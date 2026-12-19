"""헤더 단테: 스톱워치가 멈춰 있어도, 움직여도, 멈춘 뒤에도 불꽃 그림이 계속 바뀌고 헤더 높이는 제목 글자 기준 그대로
(xvfb-run -a -s "-screen 0 1366x768x24" python tests/ui_header_mascot_smoke.py)"""
import pathlib, sys, tempfile, time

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
h = app.header
r = app.root


def pump(sec):
    t = time.time() + sec
    while time.time() < t:
        r.update(); time.sleep(0.02)


pump(0.3)
assert h._mitem is not None and len(h._mphotos) == 4
assert int(h["height"]) == int(h.title_font.metrics("linespace") * 1.3) + 4, "헤더 높이가 제목 글자 기준에서 달라졌다"
assert max(p.height() for p in h._mphotos) <= int(h["height"]), "그림이 헤더보다 크다"
widths = {p.width() for p in h._mphotos}
assert len(widths) == 1, "장마다 너비가 달라 글자가 흔들린다"


def frames_seen(sec):
    seen = set()
    t = time.time() + sec
    while time.time() < t:
        r.update(); seen.add(h._mi); time.sleep(0.02)
    return seen


assert len(frames_seen(1.6)) >= 3, "대기 중 불꽃이 안 탄다"
app.stopwatch.start()
assert len(frames_seen(1.6)) >= 3, "스톱워치가 움직일 때 불꽃이 멈췄다"
app.stopwatch.toggle()  # 일시정지
assert len(frames_seen(1.6)) >= 3, "일시정지에서 불꽃이 멈췄다"
app.stopwatch.stop()
assert len(frames_seen(1.6)) >= 3, "정지 뒤 불꽃이 멈췄다"
# 글자 배율을 바꿔도 계속
app.ui_var.set(1.6); app._on_ui_scale()
assert len(frames_seen(1.6)) >= 3
app.close()
print("header mascot ok")
