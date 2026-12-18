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
# 5) 자동 받기: 켜져 있으면 update_auto, 같은 버전은 한 번만, 끄면 일반 알림
app.settings.startup_update_check = True
app.settings.auto_update = True
app.settings.auto_update_tag = ""
updater.check_latest = lambda *a, **k: Info()
app._startup_update_check(); time.sleep(0.3)
m = app.out_q.get_nowait(); assert m.kind == "update_auto", m.kind
app.settings.auto_update_tag = "v9.9.9"  # 이미 시도한 버전
app._startup_update_check(); time.sleep(0.3)
m = app.out_q.get_nowait(); assert m.kind == "update_notice", m.kind
app.settings.auto_update = False
app.settings.auto_update_tag = ""
app._startup_update_check(); time.sleep(0.3)
m = app.out_q.get_nowait(); assert m.kind == "update_notice", m.kind
# 체크박스: 켜면 저장되고 시도 기록이 지워진다
app.settings.auto_update_tag = "v1.0.0"
app.auto_update_var.set(True); app._on_auto_update()
assert app.settings.auto_update is True and app.settings.auto_update_tag == ""
app.auto_update_var.set(False); app._on_auto_update(); assert app.settings.auto_update is False
print("toast ok")
app.root.destroy()
