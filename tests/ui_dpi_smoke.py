"""앱 글자 배율(ui_scale)과 Windows 화면 배율(tk scaling = dpi/72)을 따로 보고 확인한다.
화면 배율 100% / 125% / 150% 로 열었을 때, 배율이 다른 모니터로 옮겼을 때(set_monitor_dpi), 1.0 -> 2.0 -> 1.0 왕복 뒤에
창 폭이 돌아오는지, 글자·버튼이 잘리지 않는지, 하단 버튼이 보이는지.
(xvfb-run -a -s "-screen 0 2560x1600x24" python tests/ui_dpi_smoke.py)"""
import pathlib, sys, tempfile
import tkinter as tk
import tkinter.font as tkfont

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


DPIS = {100: 96, 125: 120, 150: 144}


def build(dpi):
    d = pathlib.Path(tempfile.mkdtemp())
    st = Settings(path=d / "settings.json")
    st.ui_scale = 1.0; st.ui_scale_user = True  # 같은 앱 배율로 연다
    app = ui.App(PackRepository(ROOT / "LimbusOverlay"), st, lambda: Dummy(), lambda: Dummy(), d)
    app.set_monitor_dpi(dpi)
    return app


def settle(app):
    for _ in range(5):
        app.root.update_idletasks(); app.root.update()


def clipped(app):
    """보이는 글자 칸(라벨·버튼)이 필요한 너비보다 좁게 배정된 것들."""
    bad = []

    def walk(w):
        if not w.winfo_ismapped():
            return
        if isinstance(w, (tk.Label, tk.Button)) or w.winfo_class() in ("TLabel",):
            try:
                text = str(w.cget("text"))
            except tk.TclError:
                text = ""
            if text and not int(w.cget("wraplength") or 0) and w.winfo_width() + 2 < w.winfo_reqwidth():
                bad.append((str(w), text[:12], w.winfo_width(), w.winfo_reqwidth()))
        for c in w.winfo_children():
            walk(c)

    walk(app.root)
    return bad


def widths(app):
    settle(app)
    return app.root.winfo_width()


res = {}
for pct, dpi in DPIS.items():
    app = build(dpi)
    settle(app)
    assert abs(app.pixel_factor() - dpi / 96) < 0.01, (pct, app.pixel_factor())
    sh = app.root.winfo_screenheight()
    for key in ("overlay", "deck", "schema", "tools"):
        app.tabs.select(key); settle(app)
        bad = clipped(app)
        assert not bad, (pct, key, "글자가 잘린다", bad[:4])
        for b in app._buttons[-2:]:
            assert b.winfo_rooty() + b.winfo_height() <= sh, (pct, key, "하단 버튼이 화면 밖")
        # 글자 높이가 배율에 맞게 커졌는지: 기본 글자 한 줄 높이(px)
    app.tabs.select("overlay"); settle(app)
    res[pct] = (app.root.winfo_width(), tkfont.nametofont("TkDefaultFont").metrics("linespace"), app._buttons[-2].winfo_height())
    # 앱 배율 왕복: 1.0 -> 2.0 -> 1.0 (두 번)
    first = widths(app)
    for _ in range(2):
        app.ui_var.set(2.0); app._on_ui_scale(); settle(app)
        assert not clipped(app), (pct, "2.0배에서 글자가 잘린다")
        app.ui_var.set(1.0); app._on_ui_scale()
        assert widths(app) == first, (pct, "왕복 뒤 창 폭이 달라졌다", first, widths(app))
    # 다른 배율 모니터로 옮기기: 150% -> 100% -> 125% -> 처음, 폭이 그 배율의 처음 값과 같아야 한다
    for other in (96, 144, 120, dpi):
        app.set_monitor_dpi(other); settle(app)
    assert widths(app) == first, (pct, "모니터를 옮겼다 돌아온 뒤 폭이 달라졌다", first, widths(app))
    assert not clipped(app)
    app.root.destroy()

w100, w125, w150 = res[100][0], res[125][0], res[150][0]
assert w100 < w125 < w150, res
assert res[100][1] < res[125][1] < res[150][1], ("글자가 배율에 따라 커지지 않는다", res)
assert res[100][2] < res[125][2] < res[150][2], ("버튼이 배율에 따라 커지지 않는다", res)
for pct in (125, 150):  # 픽셀 칸도 글자와 같은 비율로 커진다 (+-12%)
    r = res[pct][0] / w100
    assert abs(r - pct / 100) < 0.12, (pct, "창 폭이 화면 배율과 어긋난다", r)
print("dpi ok", res)
