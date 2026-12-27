"""덱 메모 '팩 고르기' 서랍: 왼쪽으로 열리고 (본 화면은 제자리), 닫으면 원래 위치 · 크기로 돌아온다
(xvfb-run -a -s "-screen 0 1366x900x24" python tests/ui_deck_drawer_left_smoke.py)"""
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
app.root.geometry("+700+60")
app.open_decks(); app.root.update()
w = app._deck_win


def pump(sec=0.3):
    end = time.time() + sec
    while time.time() < end:
        app.root.update(); time.sleep(0.01)


w._new(); pump(0.2)
x0, wd0 = w.win.winfo_x(), w.win.winfo_width()
right0 = x0 + wd0
w._pick_slot(0); pump(0.8)
x1, wd1 = w.win.winfo_x(), w.win.winfo_width()
print("before", x0, wd0, "open", x1, wd1)
assert wd1 > wd0 and x1 + wd1 == right0 and x1 < x0, "왼쪽으로 열려야 함 (오른쪽 끝 고정)"
pk = w._picker.frame
assert pk.winfo_rootx() + pk.winfo_width() <= w.win.winfo_rootx() + wd1
w._picker._click(w._picker.packs[0]); pump(0.8)  # 한 개 고르면 닫힘
x2, wd2 = w.win.winfo_x(), w.win.winfo_width()
print("closed", x2, wd2)
assert abs(x2 - x0) <= 2 and abs(wd2 - wd0) <= 2
print("OK")
