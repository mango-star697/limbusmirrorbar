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

import time


def pump(sec=0.4):
    end = time.time() + sec
    while time.time() < end:
        app.root.update()
        time.sleep(0.01)


# ---- 덱 만들기 → 1~4층 (서랍이 옆으로 열렸다 닫힘) ----
w._new(); pump(0.1)
assert len(app.decks.decks) == 1 and w.slot_btns[0].cget("state") == "normal"
assert w.slot_btns[1].cget("state") == "disabled" and w.mid_btn.cget("state") == "disabled"
base_w = w.win.winfo_width()
deck = app.decks.decks[0]
for i in range(4):
    w._pick_slot(i); pump(0.5)
    pk = w._picker
    assert pk is not None and all(i + 1 in p.floors for p in pk.packs), "그 층에 나오는 팩만 보여야 함"
    assert w.win.winfo_width() >= base_w + 300, ("서랍이 열려야 함", w.win.winfo_width(), base_w)
    pk._click(pk.packs[0]); pump(0.5)
    assert w._picker is None and w.win.winfo_width() == w.win.winfo_reqwidth(), ("서랍이 닫혀야 함", w.win.winfo_width(), w.win.winfo_reqwidth())
assert len(deck.packs) == 4, deck.packs
for i in range(4):
    assert i + 1 in repo.get_pack_by_id(deck.packs[i].id).floors, (i, deck.packs[i])

# ---- 열려 있는 서랍을 다른 팩 고르기로 바꾸기 / 닫기 ----
w._pick_slot(0); pump(0.5)
first = w._picker
w._pick_mid(); pump(0.1)
assert w._picker is not first and w._picker.multi
assert w.win.winfo_width() >= base_w + 300
w._close_picker(); pump(0.5)
assert w._picker is None and w.win.winfo_width() == w.win.winfo_reqwidth()
assert w.late_btn.cget("state") == "disabled", "5~10층을 채우기 전에는 11층 이후를 못 고름"

# ---- 5~10층: 6개까지 / 11층 이후: 따로 5개까지 ----
w._pick_mid(); pump(0.5)
pk = w._picker
assert pk.limit == 6 and all(any(4 < f <= 10 for f in p.floors) for p in pk.packs)
assert not any(all(f > 10 for f in p.floors) for p in pk.packs), "11층부터만 나오는 팩은 5~10층에 안 보임"
for p in pk.packs[:6]:
    pk._click(p)
assert len(pk.selected) == 6
pk._click(pk.packs[6]); pump(0.05)
assert pk.packs[6].pack_id not in pk.selected and "6개까지" in pk.notice_var.get()
assert pk._reason(pk.packs[7].pack_id) is not None and pk._reason(pk.packs[0].pack_id) is None
pk._finish(); pump(0.5)
assert w._picker is None and len(deck.packs) == 10 and len(D.mid(deck)) == 6
assert w.late_btn.cget("state") == "normal"

w._pick_late(); pump(0.5)
pk = w._picker
assert pk.limit == 5 and pk.packs and all(any(f > 10 for f in p.floors) for p in pk.packs)
taken = {r.id for r in deck.packs}
assert not any(p.pack_id in taken for p in pk.packs)
for p in pk.packs[:7]:
    pk._click(p)
assert len(pk.selected) == 5 and "5개까지" in pk.notice_var.get()
pk._finish(); pump(0.5)
assert len(deck.packs) == 15 and len(D.late(deck)) == 5
assert w.clear_btns[3].cget("state") == "disabled"  # 5층 이후가 있으면 4층은 못 비운다

# 5~10층을 6개 아래로 줄이면 11층 이후는 비워진다
w._pick_mid(); pump(0.5)
w._picker._click(w._picker.packs[0]); w._picker._finish(); pump(0.5)  # 하나 해제
assert len(deck.packs) == 9 and D.late(deck) == [] and "비웠어요" in w.msg_var.get()
w._pick_mid(); pump(0.5)
w._picker._click(next(p for p in w._picker.packs if p.pack_id not in w._picker.selected)); w._picker._finish(); pump(0.5)
assert len(deck.packs) == 10  # 다시 6개로
w._pick_late(); pump(0.5)
w._picker._click(w._picker.packs[0]); w._picker._finish(); pump(0.5)
assert len(deck.packs) == 11

# ---- 이름 바꾸기 / 코드 복사 → 붙여넣기 ----
w.name_var.set("내 테스트 덱"); w._commit_name()
assert app.decks.decks[0].name == "내 테스트 덱"
w._copy(); app.root.update()
code = app.root.clipboard_get()
assert code.startswith("GDB2:"), code[:20]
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
