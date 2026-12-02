"""창 따라가기 스모크: 가짜 창 위치로 오버레이 이동/숨김/좌우 배치를 확인 (xvfb-run -a python tests/ui_follow_smoke.py)."""
import pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings
from geodeonbar.tracker import Action


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
s = Settings(path=d / "settings.json")
repo = PackRepository(ROOT / "LimbusOverlay")
app = ui.App(repo, s, lambda: Dummy(), lambda: Dummy(), d)
pack = next(p for p in repo.packs if p.gifts)
app.last_action = Action("show", pack, frozenset(), empty_message=False)

state = {"v": ((100, 50, 1600, 900), True)}
app.worker.probe = lambda: state["v"]


def step():
    app._follow()
    app.root.update()


def pos():
    return app.overlay.win.winfo_x(), app.overlay.win.winfo_y()


app.last_geo = (100, 50, 1600, 900)
app._render(app.last_action, app.last_geo)
app.root.update()
x0, y0 = pos()
assert (x0, y0) == (100, 50 + 225), (x0, y0)

state["v"] = ((300, 120, 1600, 900), True)   # 창 이동 -> 따라감
step(); app.root.update()
assert pos() == (300, 120 + 225), pos()

state["v"] = ((300, 120, 1600, 900), False)  # 다른 앱이 앞 -> 숨김
step()
assert not app.overlay.visible

state["v"] = ((300, 120, 1600, 900), True)   # 다시 게임 -> 복귀
step(); app.root.update()
assert app.overlay.visible and pos() == (300, 345)

state["v"] = (None, False)                   # 최소화 -> 숨김
step()
assert not app.overlay.visible

state["v"] = ((300, 120, 1600, 900), True)
step(); app.root.update()
assert app.overlay.visible

s.overlay_side = "right"; s.overlay_y = 0.5; app.side_var.set("right"); app.ypos_var.set(0.5)
app._on_pos(); app.root.update()
w = app.overlay.win.winfo_width()
assert pos() == (300 + 1600 - w, 120 + 450), (pos(), w)
print("follow ok", pos(), w)
app.root.destroy()
