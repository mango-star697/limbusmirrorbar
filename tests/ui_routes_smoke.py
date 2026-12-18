"""팩 기록 상세 화면 스모크 (xvfb-run -a python tests/ui_routes_smoke.py)."""
import pathlib, sys, tempfile, time
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings
from geodeonbar.worker import Msg


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
repo = PackRepository(ROOT / "LimbusOverlay")
app = ui.App(repo, Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
packs = repo.packs
gifts = [g for p in packs for g in p.gifts]
for i in range(3):
    for _ in range(3):
        app.routes.observe(i + 1, packs[i].pack_id, packs[i].pack_name)
app._handle(Msg("gifts", "acquire", payload=({gifts[0].id}, 1)))
app._handle(Msg("gifts", "observe", payload=({gifts[1].id}, 1)))
app._handle(Msg("gifts", "owned", payload=({gifts[2].id}, 3)))
assert app.routes.gifts[1] == [gifts[0].id] and app.routes.gifts[0] == [gifts[1].id]
assert app.routes.unknown == [gifts[2].id]
app.routes.set_run_blessings([2, 0, 1] + [0] * 7)
assert app.routes.run_blessings[:3] == [2, 0, 1]
app.open_routes(); app.root.update()
w0 = app._route_win
w0._toggle_bless(); app.root.update()  # 가호 고치기 칸이 열려도 안 깨진다
w0._toggle_bless(); app.root.update()
w = app._route_win
assert w.alive()
app.open_routes()
assert app._route_win is w
w._edit(4); app.root.update()  # 빠진 4층 편집창
assert w.editing == 4
w._edit(4); w._edit(1); app.root.update()
assert w.editing == 1
w._handle = None
app._handle(Msg("gifts", "acquire", payload=({gifts[3].id}, 2)))  # 편집 중에도 안 깨짐
app.root.update()
w.close(); app.root.update()
assert app._route_win is None
# 덱 저장: 1~3층 + 시작 관측
app.route_combo.current(0)
app._route_to_deck()
assert app.decks.decks and app.decks.decks[-1].observed == [gifts[1].id], app.decks.decks[-1].observed
app._handle(Msg("blessings", payload=[1] * 10))  # 시작 때 도착하면 앞 판은 지난 판으로 넘어간다
assert app.routes.run_blessings == [1] * 10 and not app.routes.current
app.root.destroy()
print("ok")
