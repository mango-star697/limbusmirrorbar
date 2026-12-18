"""작은 화면(1366x768)에서 창이 화면 안에 들어오고 아래 버튼이 보이는지 (xvfb-run -a -s "-screen 0 1366x768x24" python tests/ui_small_screen_smoke.py)"""
import pathlib, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import screenfit, ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
# 글자 크기를 직접 고른 적이 없으면 작은 화면에서 처음 배율이 낮아진다
st = Settings(path=d / "settings.json")
app = ui.App(PackRepository(ROOT / "LimbusOverlay"), st, lambda: Dummy(), lambda: Dummy(), d)
app.root.update()
sh = app.root.winfo_screenheight()
_aw, ah = screenfit.work_area(app.root)
if ah <= 800:
    assert st.ui_scale <= 1.0, st.ui_scale
for scale in (1.0, 1.4, 2.0):  # 직접 고른 배율은 그대로 두고, 아무리 커도 창이 작업 영역을 넘지 않는다
    st.ui_scale = scale; st.ui_scale_user = True
    app._apply_ui_scale()
    for key in ("overlay", "deck", "schema", "tools"):
        app.tabs.select(key); app.root.update(); app.root.update_idletasks()
        assert app.root.winfo_height() <= ah - 40, (scale, key, app.root.winfo_height(), ah)
        for b in app._buttons[-2:]:  # 새 판 시작 · 미리보기는 항상 보인다
            assert b.winfo_rooty() + b.winfo_height() <= sh, (scale, key)
# 내용이 칸보다 길면 스크롤 막대가 생기고, 짧으면 안 생긴다
sf = app._tab_scrolls["deck"]
assert sf._scrollable or sf.inner.winfo_reqheight() <= sf.cv.winfo_height() + 1
big = ui.App.__dict__["_max_body_height"]
assert big(app) >= 120
app.root.destroy()
print("small screen ok")
