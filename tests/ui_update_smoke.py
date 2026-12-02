"""업데이트 버튼 흐름 스모크 (Xvfb). 실행: xvfb-run -a python tests/ui_update_smoke.py"""
import shutil, sys, tempfile
from pathlib import Path
from unittest import mock
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from geodeonbar import ui, updater
from geodeonbar.capture import Frame
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings

tmp = Path(tempfile.mkdtemp())
data = tmp / "LimbusOverlay"
shutil.copytree(ROOT / "LimbusOverlay", data)
repo = PackRepository(data)

class G:
    def grab(self): return Frame(Image.new("RGB", (1280, 720), (30, 30, 30)), 0, 0, 1280, 720)
    def close(self): pass
class O:
    def recognize(self, img): return ""

dialogs, applied = [], []
info = updater.ReleaseInfo("v9.9.9", "새 기능 설명", "", "https://github.com/o/r/releases/download/v9.9.9/a.zip", "https://github.com/o/r/releases/download/v9.9.9/s.txt")

def run(case):
    dialogs.clear(); applied.clear()
    app = ui.App(repo, Settings.load(data), lambda: O(), lambda: G(), tmp / "diag")
    patches = [
        mock.patch.object(ui.messagebox, "askyesno", lambda t, m, **k: (dialogs.append(("ask", m)), case.get("yes", True))[1]),
        mock.patch.object(ui.messagebox, "showinfo", lambda t, m, **k: dialogs.append(("info", m))),
        mock.patch.object(ui.messagebox, "showerror", lambda t, m, **k: dialogs.append(("error", m))),
        mock.patch.object(updater, "can_self_update", lambda: case.get("block")),
        mock.patch.object(updater, "check_latest", case["check"]),
        mock.patch.object(updater, "download_and_stage", case.get("stage", lambda i, p=None: (tmp, tmp))),
        mock.patch.object(updater, "apply_and_restart", lambda s, w: applied.append((s, w))),
    ]
    for p in patches: p.start()
    app.root.after(300, app._update_check)
    app.root.after(2500, lambda: app.root.winfo_exists() and app.close())
    try:
        app.run()
    finally:
        for p in patches: p.stop()
    return app

def report(name, app):
    print(f"[{name}] info='{app.info_var.get()}' dialogs={[d[0] for d in dialogs]} applied={len(applied)}")

report("정상 업데이트", run({"check": lambda: info}))
report("최신 버전", run({"check": lambda: None}))
report("취소", run({"check": lambda: info, "yes": False}))
report("소스 실행(불가)", run({"check": lambda: info, "block": "소스로 실행 중입니다."}))
def bad(i, p=None): raise updater.UpdateError("해시가 일치하지 않습니다.")
report("해시 불일치", run({"check": lambda: info, "stage": bad}))
def noset(): raise updater.UpdateError("업데이트 저장소가 설정되지 않은 빌드입니다.")
report("저장소 미설정", run({"check": noset}))
