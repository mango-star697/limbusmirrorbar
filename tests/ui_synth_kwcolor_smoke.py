"""도감 키워드 라벨 색: 목록 오른쪽 열과 상세 제목 아래에 같은 색표, 기본/선택/호버 행 모두 대비 4.5:1 이상
(xvfb-run -a -s "-screen 0 1366x900x24" python tests/ui_synth_kwcolor_smoke.py)"""
import pathlib, sys, tempfile, time
from collections import Counter
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import ImageGrab
from geodeonbar import ui, synthui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


def lum(c):
    f = lambda v: (v / 255 / 12.92) if v / 255 <= 0.03928 else (((v / 255) + 0.055) / 1.055) ** 2.4
    r, g, b = c[:3]
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def hexrgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


assert synthui.KW_COLOR["침잠"] == "#AED7FF" and synthui.KW_COLOR["화상"] == "#FF9898"
d = pathlib.Path(tempfile.mkdtemp())
app = ui.App(PackRepository(ROOT / "LimbusOverlay"), Settings(path=d / "s.json"), lambda: Dummy(), lambda: Dummy(), d)
app.open_synth(); app.root.update()
w = app._synth_win


def pump(sec=0.3):
    end = time.time() + sec
    while time.time() < end:
        app.root.update(); time.sleep(0.01)


pump(0.5)
lb = w.lb
# 화상·출혈·침잠·충전이 섞인 목록 (처음 나오는 행들에서 골라 맨 위로 보이게 한다)
want = ["화상", "출혈", "침잠", "충전"]
idx = {}
for i, a in enumerate(lb.aux):
    if a in want and a not in idx:
        idx[a] = i
assert set(idx) == set(want), idx
rows = sorted(idx.values())
print("rows", idx)


def row_box(i):
    lines_all, ys, aux_x, total = lb._layout()
    return ys[i], ys[i + 1], aux_x


def measure(i, kw):
    """i 행을 화면에 보이게 하고, 그 행의 키워드 글자 영역에서 배경색(가장 많은 색)과 글자색(배경과 가장 먼 색)을 잰다."""
    lb.top = max(0, row_box(i)[0] - 4); lb._draw(); pump(0.15)
    y0, y1, ax = row_box(i)
    x = lb.winfo_rootx() + int(ax); y = lb.winfo_rooty() + int(y0 - lb.top)
    img = ImageGrab.grab((x, y + 4, x + 70, y + int(y1 - y0) - 4)).convert("RGB")
    px = list(img.getdata())
    bg = Counter(px).most_common(1)[0][0]
    fg = max(px, key=lambda c: abs(lum(c) - lum(bg)))
    return bg, fg


# 상세 제목 아래도 같은 색
for kw, i in idx.items():
    lb.sel = i; w.show(); pump(0.1)
    tr = w.txt.tag_ranges("kw_" + kw)
    assert tr, kw
    assert str(w.txt.tag_cget("kw_" + kw, "foreground")).upper() == synthui.KW_COLOR[kw].upper()
    assert w.txt.get(tr[0], tr[1]).strip() == kw

for state in ("기본", "선택", "호버"):
    for kw, i in idx.items():
        lb.sel = i if state == "선택" else -1 if hasattr(lb, "sel") else None
        lb.hover = i if state == "호버" else None
        # 기본 상태 행을 재려면 선택이 다른 행이어야 한다
        if state == "기본":
            lb.sel = rows[0] if i != rows[0] else rows[1]
        lb._draw(); pump(0.1)
        bg, fg = measure(i, kw)
        want_c = hexrgb(synthui.kw_color(kw, {'기본': 'normal', '선택': 'selected', '호버': 'hover'}[state]))
        r = ratio(want_c, bg)
        print(state, kw, "bg", bg, "contrast %.1f" % r)
        assert r >= 4.5, (state, kw, bg, r)
print("OK")
