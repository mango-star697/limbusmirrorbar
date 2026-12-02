"""덱 메모 화면 스모크 (xvfb-run -a python tests/ui_deck_smoke.py)."""
import pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import deckui, decks as D, ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
repo = PackRepository(ROOT / "LimbusOverlay")
app = ui.App(repo, Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
app.open_decks(); app.root.update()
w = app._deck_win
assert w.alive()
app.open_decks()  # 두 번 눌러도 창은 하나
assert app._deck_win is w

# ---- 진짜 PackPicker: 카드 수 = 후보 수, 누르면 선택 ----
got = []
cands = [p for p in repo.packs if 1 in p.floors]
pk = deckui.PackPicker(w.win, "1층", cands, set(), False, w.icons, 1.4, got.extend)
app.root.update()
assert len(pk.cards) == len(cands) and cands, (len(pk.cards), len(cands))
pk._click(cands[0]); app.root.update()
assert got == [cands[0]]

# ---- 덱 만들기 → 1~4층 → 5층 이후 ----
w._new(); app.root.update()
assert len(app.decks.decks) == 1 and w.slot_btns[0].cget("state") == "normal"
assert w.slot_btns[1].cget("state") == "disabled" and w.pool_btn.cget("state") == "disabled"


class StubPicker:
    """고르는 창 대신, 후보 중 처음 몇 개를 바로 고른 것처럼 동작."""
    last = None
    def __init__(self, owner, title, packs, selected_ids, multi, icons, scale, on_done, hint=""):
        StubPicker.last = (title, packs, multi)
        on_done(packs[:3] if multi else packs[:1])


deckui.PackPicker = StubPicker
for i in range(4):
    w._pick_slot(i); app.root.update()
deck = app.decks.decks[0]
assert len(deck.packs) == 4, deck.packs
for i in range(4):  # 각 층에는 그 층에 나올 수 있는 팩만 들어간다
    assert i + 1 in repo.get_pack_by_id(deck.packs[i].id).floors, (i, deck.packs[i])
assert w.pool_btn.cget("state") == "normal"
w._pick_pool(); app.root.update()
assert StubPicker.last[2] is True and len(deck.packs) == 7, len(deck.packs)
assert w.clear_btns[3].cget("state") == "disabled"  # 5층 이후가 있으면 4층은 못 비운다

# ---- 이름 바꾸기 / 코드 복사 → 붙여넣기 ----
w.name_var.set("내 테스트 덱"); w._commit_name()
assert app.decks.decks[0].name == "내 테스트 덱"
w._copy(); app.root.update()
code = app.root.clipboard_get()
assert code.startswith("GDB1:"), code[:20]
w._paste(); app.root.update()
assert len(app.decks.decks) == 2 and app.decks.decks[1].packs == deck.packs, "붙여넣기로 같은 덱이 생겨야 함"
print("가져오기 메시지:", w.msg_var.get())

app.root.clipboard_clear(); app.root.clipboard_append("엉터리"); w._paste()
assert "공유 코드가 아니에요" in w.msg_var.get() and len(app.decks.decks) == 2
for _ in range(20):
    w._new()
assert len(app.decks.decks) == 15 and "15개" in w.msg_var.get()

# ---- 저장되어 다시 열면 그대로 ----
from geodeonbar.decks import DeckStore
assert len(DeckStore(d / "decks.json").decks) == 15
print("deck ui ok")
app.root.destroy()
