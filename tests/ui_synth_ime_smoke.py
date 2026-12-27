"""기프트 도감: 한글을 조합 중인 글자도 확정 전에 바로 검색에 반영된다 (IME 읽기를 흉내 내서 확인)."""
import pathlib, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import tkinter as tk
from geodeonbar import imecomp
from geodeonbar.synthui import SynthWindow

assert imecomp.merge("가나", 1, "다") == "가다나" and imecomp.merge("가", 1, "") == "가"
root = tk.Tk(); root.withdraw()
w = SynthWindow(root, 1.0)
def pump(t=0.3):
    e = time.time() + t
    while time.time() < e:
        root.update(); time.sleep(0.01)
pump()
imecomp.AVAILABLE = True
state = {"c": ""}
imecomp.composing = lambda: state["c"]
w.entry.focus_force(); pump()
n_all = len(w.shown)
state["c"] = "달"; pump(0.3)  # 칸은 비어 있고 '달'만 조합 중
assert w.q.get() == "" and 0 < len(w.shown) < n_all, (len(w.shown), n_all)
assert any("달의 기억" in r["name"] for r in w.shown)
state["c"] = ""; w.entry.insert(0, "달"); pump(0.3)  # 확정되어 칸에 들어감
assert w._comp == "" and any("달의 기억" in r["name"] for r in w.shown)
w.close(); root.destroy(); print("OK")
