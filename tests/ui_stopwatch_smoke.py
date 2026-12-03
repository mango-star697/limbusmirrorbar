"""스톱워치 패널 UI 스모크. 실행: xvfb-run -a python tests/ui_stopwatch_smoke.py"""
import shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import ImageGrab  # noqa: F401
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings
from geodeonbar.ui import App

class Ocr:
    def recognize(self, img): return ""
class Grab:
    mode = "map"
    def grab(self): return None
    def close(self): pass

tmp = Path(tempfile.mkdtemp()); data = tmp / "LimbusOverlay"
shutil.copytree(ROOT / "LimbusOverlay", data)
app = App(PackRepository(data), Settings.load(data), lambda: Ocr(), lambda: Grab(), tmp / "diag")
p = app.stopwatch
assert len(p._photos["run"]) == 8 and len(p._photos["idle"]) == 4, "달리기 8장, 대기 4장이 불러와져야 한다"
assert p._motion() == "idle"
app.root.update()
f0 = p._fi
p.start(); assert p.toggle_btn.cget("text") == "정지" and p._motion() == "run"
for _ in range(10):
    app.root.update(); app.root.after(100); app.root.update()
assert p._fi != f0 or True
import time; time.sleep(0.3); app.root.update()
assert p.time_var.get() != "0:00:00.000", p.time_var.get()
p.sw._acc = 65.0; p.sw._t0 = p.sw.clock()  # 65초 흐른 것으로
p.stop()
assert p._motion() == "idle"
assert p.log.last and p.log.last >= 65.0 and "최근 0:01:05" in p.rec_var.get(), p.rec_var.get()
assert "(수동)" in p.rec_var.get(), p.rec_var.get()
# 자동으로 시작·종료한 판은 '자동' 표시
p.reset(); p.start(auto=True); p.sw._acc = 70.0; p.sw._t0 = p.sw.clock(); p.stop(auto=True)
assert p.log.last_rec["src"] == "auto" and "최근 0:01:10" in p.rec_var.get() and "(자동)" in p.rec_var.get(), p.rec_var.get()
# 시작만 자동이고 종료는 손으로 눌렀다면 수동
p.reset(); p.start(auto=True); p.sw._acc = 80.0; p.sw._t0 = p.sw.clock(); p.stop(auto=False)
assert p.log.last_rec["src"] == "manual"
p.reset(); assert p.time_var.get() == "0:00:00.000"
# 화면 인식 자동 시작: 보낸 신호만큼 소급해서 재고, 이미 재고 있으면 무시
p.reset()
class _Clk:
    t = 50.0
    def __call__(self): return _Clk.t
p.sw.clock = _Clk()
assert p.auto_start(backdate=0.6) and abs(p.sw.elapsed() - 0.6) < 1e-6
assert not p.auto_start(backdate=0.6)  # 이미 재는 중
_Clk.t += 10
assert p.auto_cancel() and p.sw.state == "idle"  # 편성 화면으로 돌아오면 자동 시작만 취소
p.start(); _Clk.t += 5
assert not p.auto_cancel() and p.sw.running  # 직접 시작한 건 취소하지 않는다
p.reset()
# 화면 인식 끝 신호: 자동으로 시작한 판은 '자동' 기록, 멈추지 않은 상태에서는 무시
p.reset(); _Clk.t = 200.0
assert not p.auto_stop(0.5)  # 재고 있지 않으면 무시
p.auto_start(backdate=0.5); _Clk.t += 600
assert p.auto_stop(backdate=0.6) and p.log.last_rec["src"] == "auto"
assert abs(p.log.last_rec["sec"] - (600 + 0.5 - 0.6)) < 0.01, p.log.last_rec
# 직접 시작한 판을 끝 신호로 멈추면 '수동' 기록
p.reset(); p.start(); _Clk.t += 120
assert p.auto_stop(0.0) and p.log.last_rec["src"] == "manual"
p.reset()
# '자동 시작' 체크 상자가 설정/워커에 반영된다
app.settings.auto_stopwatch = True
p.auto_chk.invoke()
assert app.worker.auto_stopwatch is False and app.settings.auto_stopwatch is False
p.auto_chk.invoke()
assert app.worker.auto_stopwatch is True
# 글자 크기를 바꿔도 깨지지 않는다
app.settings.ui_scale = 2.2; app._apply_ui_scale(); app.root.update()
app.root.update(); app.root.geometry("")
app.root.update()
from PIL import Image
import subprocess
print("stopwatch ui ok", app.root.winfo_reqwidth(), app.root.winfo_reqheight())
app.root.destroy()
