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
app.root.update(); MW, MH = app.root.winfo_width(), app.root.winfo_height()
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

# ---- 메인 화면과 같은 크기 ----
assert abs(app.root.winfo_width() - MW) <= 2 and abs(app.root.winfo_height() - MH) <= 2, (app.root.winfo_width(), app.root.winfo_height(), MW, MH)
# ---- 팩 목록은 그 층에 나오는 팩만, 층별 가호 입력칸은 없음 ----
f1 = {p.pack_name for p in w._packs_for(1)}
assert f1 and all(any(x == 1 for x in p.floors) for p in w._packs_for(1)), "1층 목록에 다른 층 팩이 섞임"
assert len(f1) < len({p.pack_name for p in repo.packs})
assert all(any(4 < x <= 10 for x in p.floors) for p in w._packs_for(6))
print("floor filter OK", len(f1), "/", len({p.pack_name for p in repo.packs}))

# ---- 시작 가호: 눌러서 노강→1강→2강, 전체 버튼 ----
import tkinter as tk
w._bless_edit = True; w.render(); app.root.update()
def find(widget, text):
    for c in widget.winfo_children():
        if isinstance(c, tk.Button) and c.cget("text").startswith(text):
            return c
        r = find(c, text)
        if r is not None:
            return r
first = find(w.inner, "시작의 별")
assert first is not None and first.cget("text").endswith("2강"), first.cget("text") if first else None  # 앞서 [2,0,1,...] 로 맞춰 둠
first.invoke(); assert first.cget("text").endswith("노강")
first.invoke(); assert first.cget("text").endswith("1강")
find(w.inner, "전체 ++").invoke()
assert all(find(w.inner, n).cget("text").endswith("2강") for n in ("성간여행", "완전한 가능성"))
find(w.inner, "전체 +").invoke()
assert find(w.inner, "쏟아지는 유성우").cget("text").endswith("1강")
find(w.inner, "저장").invoke(); app.root.update()
assert app.routes.run_blessings == [1] * 10, app.routes.run_blessings
print("blessing buttons OK")


w.close(); app.root.update()
assert app._route_win is None
assert abs(app.root.winfo_width() - MW) <= 2 and abs(app.root.winfo_height() - MH) <= 2, "닫으면 원래 크기"

# 덱 저장: 1~3층 + 시작 관측
app.route_combo.current(0)
app._route_to_deck()
assert app.decks.decks and app.decks.decks[-1].observed == [gifts[1].id], app.decks.decks[-1].observed
app._handle(Msg("blessings", payload=[1] * 10))  # 시작 때 도착하면 앞 판은 지난 판으로 넘어간다
assert app.routes.run_blessings == [1] * 10 and not app.routes.current
app.root.destroy()
print("ok")
