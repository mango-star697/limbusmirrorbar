"""기프트 도감 조합식: 팩 이름(굵게) 아래 줄에 그 팩 재료 이름만 (구분 기호 없이), 두 줄의 글자 시작 위치가 같다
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


w.q.set("데스페라도"); w._q_refresh(); pump(0.5)
txt = w.txt.get("1.0", "end")
assert "호박색 어스름의 시련\n노이즈 섞인 무전기, 부리 모양 목걸이\n" in txt, txt[:300]
assert "시련 ·" not in txt and "시련  ·" not in txt
# 두 줄 글자 시작 x 위치가 같다
i = w.txt.tag_ranges("packname")[0]  # 팩 이름(굵게)
x1 = w.txt.bbox(i)[0]
j = w.txt.search("노이즈 섞인 무전기, 부리", i, "end")
x2 = w.txt.bbox(j)[0]
print("x", x1, x2)
assert abs(x1 - x2) <= 1
print("OK")
