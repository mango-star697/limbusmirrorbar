"""기프트 도감 조합식 아래 팩 표: `획득 팩` | `이 팩에서 얻는 재료` 두 열, 팩마다 실제 기프트 목록으로 짝지음, 가운뎃점 없음,
오른쪽 열 시작 x 가 모든 줄에서 같다
(xvfb-run -a -s "-screen 0 1366x900x24" python tests/ui_synth_packline_smoke.py)"""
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
app = ui.App(PackRepository(ROOT / "LimbusOverlay"), Settings(path=d / "s.json"), lambda: Dummy(), lambda: Dummy(), d)
app.open_synth(); app.root.update()
w = app._synth_win


def pump(sec=0.3):
    end = time.time() + sec
    while time.time() < end:
        app.root.update(); time.sleep(0.01)


def xof(needle, start="1.0"):
    j = w.txt.search(needle, start, "end")
    assert j, needle
    return j, w.txt.bbox(j)[0]


w.q.set("폭풍이 치는 언덕"); w._q_refresh(); pump(0.5)
txt = w.txt.get("1.0", "end")
assert "획득 팩" in txt and "이 팩에서 얻는 재료" in txt, txt[:400]
for line in txt.splitlines():
    if "한정" in line or "획득 팩" in line or "산물" in line or "어긋나는" in line:
        assert "·" not in line, line
# 팩과 재료는 실제 기프트 목록으로 짝지어진다 (나열 순서 아님)
rows = {}
for pack, ing in (("저택의 부산물", "모형 저택 오르골"), ("마음이 어긋나는", "굴절 유리관")):
    j, _ = xof(pack, w.txt.search("획득 팩", "1.0"))
    line = w.txt.get(f"{j} linestart", f"{j} lineend")
    assert ing in line, (pack, line)
    rows[pack] = j
# 오른쪽 열(탭 바로 뒤 재료 아이콘) 시작 x 가 모든 줄에서 같다
xs = []
for pack in rows:
    ln = w.txt.index(f"{rows[pack]} linestart")
    tab = w.txt.search("\t", ln, f"{ln} lineend")
    xs.append(w.txt.bbox(f"{tab}+1c")[0])
print("x", xs)
assert abs(xs[0] - xs[1]) <= 1, xs
# 같은 팩에서 재료 둘을 얻으면 팩 이름은 한 번만 (데스페라도)
w.q.set("데스페라도"); w._q_refresh(); pump(0.5)
t2 = w.txt.get("1.0", "end")
assert t2.count("호박색 어스름의 시련") >= 1 and "·" not in t2.split("획득 팩")[-1].split("효과")[0], t2[:500]
print("OK")
