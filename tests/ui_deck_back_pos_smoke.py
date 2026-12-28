"""팩 고르기를 연 채로 '돌아가기'를 눌러도 창이 원래 자리에 오는지 (xvfb-run -a python tests/ui_deck_back_pos_smoke.py)."""
import pathlib, sys, tempfile, time
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import decks as D, ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
repo = PackRepository(ROOT / "LimbusOverlay")
app = ui.App(repo, Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
root = app.root


def pump(sec=0.4):
    end = time.time() + sec
    while time.time() < end:
        root.update()
        time.sleep(0.01)


root.geometry("+700+120"); pump(0.2)
x0, y0 = root.winfo_x(), root.winfo_y()
app.open_decks(); pump(0.3)
w = app._deck_win
w._new(); pump(0.1)
deck = w.deck
for i in range(4):
    p = next(p for p in repo.packs if (i + 1) in p.floors and p.pack_id not in {r.id for r in deck.packs})
    D.set_slot(deck, i, D.ref_of(p))
w.refresh(); pump(0.1)
x1, y1 = root.winfo_x(), root.winfo_y(); w1 = None

for label, wait in (("열린 채로", 0.6), ("열리는 중에", 0.0)):
    w._pick_mid(); pump(wait)
    if wait:
        assert root.winfo_x() < x1, ("서랍이 왼쪽으로 열려야 함", root.winfo_x(), x1)
    w.close(); pump(0.4)
    assert (root.winfo_x(), root.winfo_y()) == (x1, y1), (label, "돌아가기 뒤 위치", (root.winfo_x(), root.winfo_y()), (x1, y1))
    app.open_decks(); pump(0.3)
    w = app._deck_win
    deck = w.deck
print("OK")
