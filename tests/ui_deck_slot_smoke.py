"""덱 메모 1~4층 행: 마우스를 올렸다 떼도 아이콘 · 층 번호 · 팩 이름 · 화살표가 같은 자리에 있고, 버튼 어디를 눌러도 팩 고르기가 열리며,
고른 뒤 새 아이콘이 유지되는지 (xvfb-run -a -s "-screen 0 1366x900x24" python tests/ui_deck_slot_smoke.py)"""
import pathlib, sys, tempfile, time
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import ui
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


def pump(sec=0.3):
    end = time.time() + sec
    while time.time() < end:
        app.root.update(); time.sleep(0.01)


w._new(); pump(0.1)
for i in range(4):
    w._pick_slot(i); pump(0.4)
    w._picker._click(w._picker.packs[0]); pump(0.4)
assert len(app.decks.decks[0].packs) == 4


def layout(b):
    """면(맨 아래 그림) 말고 내용 항목들의 종류 · 좌표 · 글자 · 그림 이름."""
    out = []
    for it in b.find_all()[1:]:
        t = b.type(it)
        out.append((t, tuple(round(c) for c in b.coords(it)), b.itemcget(it, "text") if t == "text" else "",
                    b.itemcget(it, "image") if t == "image" else ""))
    return out


def ev(b, name, x=10, y=10):
    b.event_generate(name, x=x, y=y)
    app.root.update()


base = [layout(b) for b in w.slot_btns]
for b, lay in zip(w.slot_btns, base):
    kinds = [k for k, *_ in lay]
    assert kinds.count("image") == 1 and kinds.count("polygon") == 1 and kinds.count("text") == 2, kinds  # 아이콘 · 화살표 · 층 번호 + 이름
    assert any(k == "text" and txt.endswith("층") for k, _c, txt, _i in lay)
    ax = [c for k, c, *_ in lay if k == "polygon"][0]
    assert ax[0] > b.winfo_width() - 30, "화살표가 오른쪽 끝에 있어야 한다"

# 같은 행에 마우스를 여러 번 올렸다 떼기, 눌렀다 놓기(밖에서 놓기 = 취소)
for rep in range(6):
    for b in w.slot_btns:
        ev(b, "<Enter>"); ev(b, "<ButtonPress-1>")
        ev(b, "<Leave>")
        ev(b, "<ButtonRelease-1>", x=-5, y=-5)
for b, lay in zip(w.slot_btns, base):
    assert layout(b) == lay, "마우스를 올렸다 뗐더니 아이콘·글자 위치가 바뀌었다"
    assert w._picker is None, "버튼 밖에서 놓았는데 팩 고르기가 열렸다"

# 올려 둔 상태에서도 같은 자리
b = w.slot_btns[1]
ev(b, "<Enter>")
assert layout(b) == base[1]
ev(b, "<Leave>")

# 버튼 어디를 눌러도 해당 층의 팩 고르기: 왼쪽 끝 / 가운데 / 화살표
for x in (6, b.winfo_width() // 2, b.winfo_width() - 14):
    ev(b, "<Enter>", x=x, y=12); ev(b, "<ButtonPress-1>", x=x, y=12); ev(b, "<ButtonRelease-1>", x=x, y=12); pump(0.5)
    assert w._picker is not None and w._picker.title_text.startswith("2층") if hasattr(w._picker, "title_text") else w._picker is not None
    w._close_picker(); pump(0.5)
    ev(b, "<Leave>")

# 클릭해서 팩을 바꾼 뒤에도 새 아이콘이 유지된다
deck = app.decks.decks[0]
old_ref = deck.packs[1].id
w._pick_slot(1); pump(0.5)
other = next(p for p in w._picker.packs if p.pack_id != old_ref and p.gifts and w.icons.get(p.gifts[0]) is not None)
w._picker._click(other); pump(0.5)
assert deck.packs[1].id == other.pack_id
want = str(w.icons.get(other.gifts[0]))
for rep in range(5):
    ev(b, "<Enter>"); ev(b, "<Leave>")
lay = layout(b)
assert [i for k, _c, _t, i in lay if k == "image"] == [want], (lay, want)
assert any(t == other.pack_name for _k, _c, t, _i in lay), "팩 이름이 새 팩으로 바뀌어야 한다"
# 이름 시작 위치는 아이콘 유무와 상관없이 층마다 같다
xs = {[c for k, c, t, _ in layout(bb) if k == "text" and not t.endswith("층")][0][0] for bb in w.slot_btns}
assert len(xs) == 1, xs
# 비우기는 옆에 따로
assert w.clear_btns[3].cget("state") == "normal" and w.clear_btns[0].cget("state") == "disabled"
app.close()
print("deck slot ok")
