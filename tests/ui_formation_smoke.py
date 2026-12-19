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


def repo_names(app):
    return app.decks.formation_names(app.decks.selected)


d = pathlib.Path(tempfile.mkdtemp())
repo = PackRepository(ROOT / "LimbusOverlay")
app = ui.App(repo, Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
app.open_decks(); app.root.update()
w = app._deck_win
w._new(); app.root.update()
assert str(w.form_copy.cget("state")) == "disabled" and str(w.form_paste.cget("state")) == "normal"
# 저장 전: 붙여넣기만 주 버튼으로 보이고 복사 · 구성 보기 · 비우기는 없다
assert w.form_paste.cget("text") == "편성 코드 붙여넣기" and w.form_paste._accent and w.form_paste.winfo_manager() == "grid"
assert not w.form_copy.winfo_manager() and not w.form_toggle.winfo_ismapped() and str(w.form_clear.cget("state")) == "disabled"
assert "아직 저장된 편성 코드가 없어요" in w.form_var.get()
# 덱 이름 근처에 추천 버튼, 공유 코드 두 영역 이름 구분
assert w.reco_btn.grid_info()["row"] == 2 and w.name_entry.grid_info()["row"] == 1
w._form_paste()  # 클립보드가 비었거나 엉뚱한 글자
w.win.clipboard_clear(); w.win.clipboard_append("엉뚱한 글자"); w.win.update()
w._form_paste()
assert not app.decks.decks[0].formation and "게임 편성 코드가 아니에요" in w.msg_var.get(), w.msg_var.get()
w.win.clipboard_clear(); w.win.clipboard_append(C3); w.win.update()
w._form_paste(); app.root.update()
assert app.decks.decks[0].formation == C3
n = len([x for x in repo_names(app) if x])
assert w.form_toggle.cget("text") == f"인격 {n}개 · 구성 보기 ▾", w.form_toggle.cget("text")
assert not w.form_list.winfo_ismapped() and w.form_list_var.get() == "", "처음에는 접혀 있어야 한다"
assert w.form_copy._accent and not w.form_paste._accent and w.form_paste.cget("text") == "새 코드 붙여넣기"
assert w.form_copy.grid_info()["column"] == 0 and w.form_paste.grid_info()["column"] == 1 and str(w.form_clear.cget("state")) == "normal"
w._form_toggle(); app.root.update()
assert "오트쿠튀르:: 르루주 부티크" in w.form_list_var.get() and w.form_toggle.cget("text").endswith("접기 ▴"), w.form_list_var.get()
w._form_toggle(); app.root.update()
assert w.form_list_var.get() == "" and str(w.form_copy.cget("state")) == "normal"
w.win.clipboard_clear(); w.win.update()
w._form_copy()
assert w.win.clipboard_get() == C3
w._form_clear(); app.root.update()
assert not app.decks.decks[0].formation and str(w.form_copy.cget("state")) == "disabled"
assert w.form_paste.cget("text") == "편성 코드 붙여넣기" and not w.form_toggle.winfo_ismapped()
# 읽을 수 없는 코드가 저장된 경우(구성을 해석 못 함): 안내 문구만
app.decks.decks[0].formation = "H4sIabc"; w.refresh(); app.root.update()
assert w.form_var.get() == "편성 코드 저장됨" and not w.form_toggle.winfo_ismapped(), w.form_var.get()
assert str(w.form_copy.cget("state")) == "normal" and w.form_paste.cget("text") == "새 코드 붙여넣기"
print("ui_formation_smoke OK")
