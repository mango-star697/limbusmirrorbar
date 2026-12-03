"""켤 때 새 버전 알림 (xvfb-run -a python tests/ui_toast_smoke.py)"""
import pathlib, sys, tempfile, time
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import ui, updater
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
app = ui.App(PackRepository(ROOT / "LimbusOverlay"), Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
app.root.update()
updater.can_self_update = lambda: None
Info = type("Info", (), {"tag": "v9.9.9", "notes": "테스트"})
# 1) 새 버전 없음 -> 조용히
updater.check_latest = lambda *a, **k: None
app._startup_update_check(); time.sleep(0.3)
app._poll_once = None
assert app.out_q.empty(), "새 버전이 없으면 알림이 없어야 함"
# 2) 새 버전 있음 -> 토스트, 3초 뒤 사라짐
updater.check_latest = lambda *a, **k: Info()
app._startup_update_check(); time.sleep(0.3)
msg = app.out_q.get_nowait(); assert msg.kind == "update_notice"
app._show_update_toast(msg.payload); app.root.update()
assert app._toast.winfo_ismapped() and "v9.9.9" in app._toast.cget("text")
t0 = time.time()
while app._toast is not None and time.time() - t0 < 5:
    app.root.update(); time.sleep(0.05)
assert app._toast is None and 2.5 < time.time() - t0 < 4, time.time() - t0
# 3) 인터넷 오류 -> 조용히
def boom(*a, **k): raise updater.UpdateError("x")
updater.check_latest = boom
app._startup_update_check(); time.sleep(0.3); assert app.out_q.empty()
# 4) 설정으로 끄면 확인 안 함
app.settings.startup_update_check = False
updater.check_latest = lambda *a, **k: Info()
app._startup_update_check(); time.sleep(0.3); assert app.out_q.empty()
print("toast ok")
app.root.destroy()
