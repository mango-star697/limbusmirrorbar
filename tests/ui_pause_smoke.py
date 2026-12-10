"""스톱워치 일시정지/계속/정지 버튼과 화면 인식 신호 (xvfb: xvfb-run -a python tests/ui_pause_smoke.py)"""
import shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings
from geodeonbar.ui import App


class Dummy:
    def __init__(self, *a, **k):
        pass


tmp = Path(tempfile.mkdtemp()); data = tmp / "LimbusOverlay"
shutil.copytree(ROOT / "LimbusOverlay", data)
app = App(PackRepository(data), Settings.load(data), lambda: Dummy(), lambda: Dummy(), tmp / "diag")
p = app.stopwatch
txt = lambda: {"play": "시작" if not p.sw.paused else "계속", "pause": "일시정지"}[p.toggle_btn.icon]
assert txt() == "시작"
p.toggle(); assert p.sw.running and txt() == "일시정지" and p._motion() == "run"
p.sw._acc = 30.0; p.sw._t0 = p.sw.clock()
p.toggle(); assert p.sw.paused and txt() == "계속" and p._motion() == "idle"
assert abs(p.sw.elapsed() - 30.0) < 1.0 and p.log.last is None  # 일시정지는 기록을 남기지 않는다
p.toggle(); assert p.sw.running and txt() == "일시정지"          # 계속
p.sw._acc = 70.0; p.sw._t0 = p.sw.clock()
p.stop()
assert p.sw.state == "stopped" and txt() == "시작" and p.log.last >= 70.0
assert "(수동)" in p.rec_var.get()
# 화면 인식 종료 신호: 일시정지 중이어도 그 판을 끝내고, 일시정지를 썼으니 '수동'
p.reset(); p.start(auto=True); p.pause(); p.sw._acc = 80.0
assert p.auto_stop() and p.sw.state == "stopped" and p.log.last == 80.0
assert "최근 0:01:20" in p.rec_var.get() and "(수동)" in p.rec_var.get(), p.rec_var.get()
# 일시정지를 안 쓴 자동 판은 그대로 '자동'
p.reset(); p.start(auto=True); p.sw._acc = 90.0; p.sw._t0 = p.sw.clock(); assert p.auto_stop()
assert "최근 0:01:30" in p.rec_var.get() and "(자동)" in p.rec_var.get(), p.rec_var.get()
# 일시정지로 남은 지난 판이 있는데 새 판 시작 신호가 오면 새로 시작
p.reset(); p.start(); p.pause()
assert p.auto_start() and p.sw.running and p.sw.elapsed() < 2
# 자동 취소는 일시정지 판을 건드리지 않는다
p.reset(); p.start(auto=True); p.pause(); assert not p.auto_cancel() and p.sw.paused
print("pause ui ok")
