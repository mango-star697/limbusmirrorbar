"""작은 화면(1366x768)에서 덱 편집 화면의 '코드 복사'·'편성 코드 복사'를 스크롤해서 실제로 누를 수 있는지
(xvfb-run -a -s "-screen 0 1366x768x24" python tests/ui_deck_small_smoke.py)"""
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


def check(scale):
    d = pathlib.Path(tempfile.mkdtemp())
    st = Settings(path=d / "settings.json")
    st.ui_scale, st.ui_scale_user = scale, True
    app = ui.App(PackRepository(ROOT / "LimbusOverlay"), st, lambda: Dummy(), lambda: Dummy(), d)
    app.root.update()
    sh = app.root.winfo_screenheight()
    # 덱 메모 탭에서 덱 관리·공유 버튼이 첫 화면(스크롤 없이)에 보인다
    app.tabs.select("deck"); app.root.update(); app.root.update_idletasks()
    sf = app._tab_scrolls["deck"]
    mgr = [b for b in app._buttons if b.cget("text") == "덱 관리 · 공유 코드 열기"]
    assert mgr, "덱 관리·공유 버튼이 없다"
    top = mgr[0].winfo_rooty() - sf.cv.winfo_rooty()
    assert 0 <= top and top + mgr[0].winfo_height() <= sf.cv.winfo_height(), (scale, top, sf.cv.winfo_height())
    app.open_decks(); app.root.update(); app.root.update_idletasks()
    dw = app._deck_win
    assert app.root.winfo_height() <= sh - 40, (scale, app.root.winfo_height(), sh)
    if not dw.deck:
        dw._new()
    dw.store.set_formation(dw.store.selected, C3)  # 편성 코드가 저장돼야 '편성 코드 복사' 버튼이 나온다
    dw._form_open = True; dw.refresh(); dw._rscroll.sync(); dw._fit_window(); app.root.update()
    rs = dw._rscroll
    cv = rs.cv

    def visible(btn):
        y0 = btn.winfo_rooty()
        return y0 >= cv.winfo_rooty() and y0 + btn.winfo_height() <= cv.winfo_rooty() + cv.winfo_height()

    def find(text):
        stack = [rs.inner]
        while stack:
            w = stack.pop()
            if w.winfo_class() == "Button" and w.cget("text") == text:
                return w
            stack.extend(w.winfo_children())
        raise AssertionError(text)

    # 휠로 내리면 두 버튼이 차례로 보이고, 누르면 실제로 동작한다 (복사하면 안내 글이 바뀐다)
    for text in ("덱 공유 코드 복사", "편성 코드 복사"):
        btn = find(text)
        for _ in range(300):
            if visible(btn):
                break
            cv.event_generate("<MouseWheel>", delta=-120, x=5, y=5)
            app.root.update()
        assert visible(btn), (scale, text, "스크롤해도 안 보인다")
        before = dw.msg_var.get()
        btn.invoke(); app.root.update()
        assert dw.msg_var.get(), (scale, text, "눌렀는데 안내 글이 안 뜬다")
    assert cv.yview()[1] >= 0.999  # 끝까지 내려갔다
    app.root.destroy()


for sc in (1.0, 1.4):
    check(sc)
print("deck small ok")
