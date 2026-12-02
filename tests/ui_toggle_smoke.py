"""표시 설정 패널: 평소엔 접혀 있고, 버튼을 눌렀을 때만 펼쳐지는지 (xvfb-run -a python tests/ui_toggle_smoke.py)."""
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
assert not app.settings_panel.winfo_ismapped(), "처음에는 접혀 있어야 함"
h0 = app.root.winfo_height()
app.toggle_btn.invoke(); app.root.update()
assert app.settings_panel.winfo_ismapped() and app.root.winfo_height() > h0
assert "▴" in app.toggle_btn.cget("text")
app.toggle_btn.invoke(); app.root.update()
assert not app.settings_panel.winfo_ismapped() and app.root.winfo_height() == h0
assert "▾" in app.toggle_btn.cget("text")
print("toggle ok")
app.root.destroy()
