"""덱 메모 화면의 편성 코드 붙여넣기/복사 확인 (xvfb-run -a python tests/ui_formation_smoke.py)."""
import pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from test_formation import C3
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
w._new(); app.root.update()
assert str(w.form_copy.cget("state")) == "disabled" and str(w.form_paste.cget("state")) == "normal"
w._form_paste()  # 클립보드가 비었거나 엉뚱한 글자
w.win.clipboard_clear(); w.win.clipboard_append("엉뚱한 글자"); w.win.update()
w._form_paste()
assert not app.decks.decks[0].formation and "게임 편성 코드가 아니에요" in w.msg_var.get(), w.msg_var.get()
w.win.clipboard_clear(); w.win.clipboard_append(C3); w.win.update()
w._form_paste(); app.root.update()
assert app.decks.decks[0].formation == C3
assert "오트쿠튀르:: 르루주 부티크" in w.form_var.get() and str(w.form_copy.cget("state")) == "normal", w.form_var.get()
w.win.clipboard_clear(); w.win.update()
w._form_copy()
assert w.win.clipboard_get() == C3
w._form_clear(); app.root.update()
assert not app.decks.decks[0].formation and str(w.form_copy.cget("state")) == "disabled"
print("ui_formation_smoke OK")
