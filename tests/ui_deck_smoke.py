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
assert w.slot_btns[1].cget("state") == "disabled" and w.pool_btn.cget("state") == "disabled"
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

# ---- 열려 있는 서랍을 다른 팩 고르기로 바꾸기 / 닫기 버튼 / 덱을 바꾸면 닫힘 ----
w._pick_slot(0); pump(0.5)
first = w._picker
w._pick_pool(); pump(0.1)
assert w._picker is not first and w._picker.multi
assert w.win.winfo_width() >= base_w + 300
w._close_picker(); pump(0.5)
assert w._picker is None and w.win.winfo_width() == w.win.winfo_reqwidth()

# ---- 5층 이후: 10층까지 팩은 10개까지, 11층부터 팩은 앞 10개를 채운 뒤에 ----
w._pick_pool(); pump(0.5)
pk = w._picker
kinds = {p.pack_id: D.pack_kind(p.floors) for p in pk.packs}
early = [p for p in pk.packs if kinds[p.pack_id] == "early"]
late = [p for p in pk.packs if kinds[p.pack_id] == "late"]
assert len(early) > 7 and late, (len(early), len(late))
pk._click(late[0]); pump(0.05)
assert late[0].pack_id not in pk.selected and "10개" in pk.notice_var.get(), "앞 10개 전에는 11층 팩을 못 고름"
for p in early[:6]:
    pk._click(p)
assert len(pk.selected) == 6
pk._click(early[6]); pump(0.05)
assert early[6].pack_id not in pk.selected and "10개까지" in pk.notice_var.get(), "10층까지 팩은 10개(1~4층 포함)까지"
assert pk._reason(early[6].pack_id) is not None and pk._reason(late[0].pack_id) is None
pk._click(late[0]); pump(0.05)
assert late[0].pack_id in pk.selected, "앞 10개가 차면 11층 팩 선택 가능"
pk._click(early[0]); pump(0.05)  # 앞 10개가 깨지면 11층 팩도 같이 빠짐
assert late[0].pack_id not in pk.selected and "같이 뺐어요" in pk.notice_var.get()
pk._click(early[0]); pk._click(late[0]); pump(0.05)
assert late[0].pack_id in pk.selected
pk._finish(); pump(0.5)
assert w._picker is None and len(deck.packs) == 4 + 7, len(deck.packs)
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
