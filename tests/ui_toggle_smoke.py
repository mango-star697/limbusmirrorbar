"""메인 창 탭 전환·미니맵 (xvfb-run -a python tests/ui_toggle_smoke.py)."""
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
fr = app._tab_scrolls  # 탭마다 스크롤 칸으로 감싸져 있어서 칸의 보임 여부로 확인한다
assert fr["overlay"].winfo_ismapped() and not fr["deck"].winfo_ismapped() and not fr["tools"].winfo_ismapped()
for k in ("deck", "tools", "overlay"):
    app.tabs.select(k); app.root.update()
    assert fr[k].winfo_ismapped() and sum(f.winfo_ismapped() for f in fr.values()) == 1, k
# 미니맵 드래그 -> 설정 반영
mm = app.minimap
class E: pass
e = E(); e.x, e.y = mm.winfo_width() - 20, int(mm.winfo_height() * 0.5)
mm._press(e); mm._release(e); app.root.update()
assert app.settings.overlay_side == "right" and 0.1 < app.settings.overlay_y < 0.85, (app.settings.overlay_side, app.settings.overlay_y)
app.segment.choose("left"); app.root.update()
assert app.settings.overlay_side == "left" and mm.side == "left"
app.alpha_row.scale.set(0.5); app.root.update()
assert app.alpha_row.value.cget("text") == "50%"
app.tabs.select("tools"); app.root.update()
app.ui_var.set(1.3); app.ui_row.scale.event_generate("<ButtonRelease-1>"); app.root.update()
print("toggle ok", app.root.winfo_width(), app.root.winfo_height())
app.root.destroy()
