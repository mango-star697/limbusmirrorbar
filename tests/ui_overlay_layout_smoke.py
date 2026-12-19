"""오버레이 탭 세로 레이아웃: 창을 세로로 늘려도 '새 판 시작' 이 설정 바로 아래에 있고, 모자라면 스크롤되며 하단 버튼이 보이는지
(xvfb-run -a -s "-screen 0 2560x1600x24" python tests/ui_overlay_layout_smoke.py)"""
import pathlib, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
app = ui.App(PackRepository(ROOT / "LimbusOverlay"), Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
r = app.root


def settle():
    for _ in range(5):
        r.update_idletasks(); r.update()


settle()
natural_h = r.winfo_height()
b_new = app._buttons[-2]
row = app.scale_row


def gap():
    return b_new.winfo_rooty() - (row.winfo_rooty() + row.winfo_height())


if r.winfo_screenheight() <= 800:  # 작은 화면: 내용이 안 들어가니 본문이 스크롤되고 하단 버튼은 보여야 한다
    sf = app._tab_scrolls["overlay"]
    assert sf._scrollable
    for b in app._buttons[-2:]:
        assert b.winfo_rooty() + b.winfo_height() <= r.winfo_screenheight()
    r.destroy()
    print("overlay layout ok (small screen)")
    raise SystemExit(0)
g0 = gap()
assert 0 <= g0 < 60, ("처음부터 빈칸이 크다", g0)

# 1) 세로로 크게 늘려도 버튼은 설정 바로 아래
r.geometry(f"{r.winfo_width()}x{natural_h + 400}"); settle()
g1 = gap()
assert g1 <= g0 + 4, ("세로로 늘렸더니 설정과 버튼 사이에 빈칸이 생겼다", g0, g1)
assert b_new.winfo_rooty() + b_new.winfo_height() <= r.winfo_rooty() + r.winfo_height()

# 2) 모자라게 줄이면 본문이 스크롤되고 하단 버튼은 계속 보인다
short = natural_h - 140
r.geometry(f"{r.winfo_width()}x{short}"); settle()
for b in app._buttons[-2:]:
    assert b.winfo_rooty() + b.winfo_height() <= r.winfo_rooty() + r.winfo_height(), "줄였더니 하단 버튼이 잘렸다"
sf = app._tab_scrolls["overlay"]
assert sf._scrollable, "모자란데 스크롤이 안 켜졌다"

# 3) 다시 늘리면 원래대로
r.geometry(f"{r.winfo_width()}x{natural_h + 200}"); settle()
assert gap() <= g0 + 4 and not sf._scrollable
# 이름 칸이 잘리지 않는다
nm = app.scale_row.name
assert nm.winfo_reqwidth() <= nm.winfo_width() + 1 and nm.winfo_width() >= nm.winfo_reqwidth()
r.destroy()
print("overlay layout ok")
