"""고난 카드 비교 화면 (xvfb-run -a python tests/ui_schema_smoke.py)"""
import json, pathlib, sys, tempfile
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
app.tabs.select("schema"); app.root.update()
assert app._tab_frames["schema"].winfo_ismapped()
app.open_schema(); app.root.update()
w = app._schema_win
assert w.alive() and not app._controls.winfo_ismapped()
app.open_schema(); assert app._schema_win is w  # 두 번 눌러도 하나
assert len(w.card_ui) == 3  # 노멀 구멍런 1층 = 카드 3장
w.card_ui[0]["vars"]["hp"].set("30"); w.card_ui[1]["vars"]["hp"].set("10"); w.card_ui[1]["vars"]["L"].set("2")
w.view.update()
cards = w.state.cards()
assert cards[0].hp == 30 and cards[1].L == 2
# 채워진 카드 중 최소가 강조된다 (카드 3은 비어 있어 비교 제외)
badges = [u["badge"].cget("text") for u in w.card_ui]
assert badges.count("딜 손실 최소") == 1 and badges[2] == "", badges
assert "필요 피해량 증가 +" in w.card_ui[0]["deal"].cget("text")
# 하드 쌍구멍: 카드 4장, 최소/2위
w.mode_var.set("hard"); w._on_mode(); w.view.update()
assert len(w.card_ui) == 4
for i, v in enumerate(("40", "10", "20", "30")):
    w.card_ui[i]["vars"]["hp"].set(v)
b = [u["badge"].cget("text") for u in w.card_ui]
assert b[1] == "딜 손실 최소" and b[2] == "딜 손실 2위", b
# 층 바꾸기 + 누적
w.page_var.set("h2"); w._on_page()
w.card_ui[0]["vars"]["hp"].set("5"); w.view.update()
assert "누적" in w.sum_var.get() and "1층" in w.sum_var.get() and "2층" in w.sum_var.get(), w.sum_var.get()
# 적 레벨 입력
w.lv_vars[2].set("70"); assert w.state.lv()[2] == 70
# 저장 -> 돌아가기 -> 다시 열면 그대로
w.close(); app.root.update()
assert app._controls.winfo_ismapped() and app._schema_win is None
saved = json.loads((d / "schema.json").read_text(encoding="utf-8"))
assert saved["mode"] == "hard" and saved["store"]["hard"]["h1"][1]["hp"] == 10
app.open_schema(); app.root.update()
assert app._schema_win.state.mode == "hard" and app._schema_win.state.cards(page="h1")[1].hp == 10
app._schema_win._clear_page(); app.root.update()
print("schema ui ok")
app.root.destroy()
