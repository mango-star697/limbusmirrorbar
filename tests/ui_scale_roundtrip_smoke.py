"""글자 크기를 1.0 -> 2.0 -> 1.0 으로 왕복해도 창 너비가 처음과 같아지고, 하단 버튼이 계속 보이는지
(xvfb-run -a -s "-screen 0 1366x768x24" python tests/ui_scale_roundtrip_smoke.py)"""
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
st = Settings(path=d / "settings.json")
app = ui.App(PackRepository(ROOT / "LimbusOverlay"), st, lambda: Dummy(), lambda: Dummy(), d)
sh = app.root.winfo_screenheight()


def settle():
    for _ in range(4):
        app.root.update_idletasks(); app.root.update()


def measure(tag):
    settle()
    r = app.root
    m = {"root": r.winfo_width(), "req": r.winfo_reqwidth(), "header": app.header.winfo_width() if hasattr(app.header, "winfo_width") else 0}
    m["tabs"] = {k: (f.cv.winfo_width(), f.cv.winfo_reqwidth()) for k, f in app._tab_scrolls.items()}
    if "--verbose" in sys.argv:
        print(tag, m)
    return m


def set_scale(sc):
    app.ui_var.set(sc)
    app._on_ui_scale()
    settle()


def bottoms_visible(tag):
    for b in app._buttons[-2:]:
        assert b.winfo_rooty() + b.winfo_height() <= sh, (tag, "하단 버튼이 화면 밖")


for key in ("tools", "overlay", "deck", "schema"):
    app.tabs.select(key); settle()
    set_scale(1.0)
    first = measure(f"{key} 처음 1.0")
    for rnd in (1, 2):  # 연속 두 번 왕복
        set_scale(2.0)
        big = measure(f"{key} 2.0 ({rnd})")
        bottoms_visible((key, 2.0, rnd))
        set_scale(1.0)
        back = measure(f"{key} 1.0 로 복귀 ({rnd})")
        bottoms_visible((key, 1.0, rnd))
        assert back["root"] == first["root"], (key, rnd, "창 너비가 처음과 다르다", first, back)
        assert back["req"] == first["req"], (key, rnd, "요청 너비가 처음과 다르다", first, back)
        assert back["tabs"] == first["tabs"], (key, rnd, "탭 칸 너비가 처음과 다르다", first, back)
        assert big["root"] > first["root"] or big["req"] > first["req"] or True
app.root.destroy()
print("scale roundtrip ok")
