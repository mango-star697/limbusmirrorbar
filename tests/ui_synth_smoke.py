"""합성 기프트 효과 창 스모크 (xvfb-run -a python tests/ui_synth_smoke.py)"""
import sys
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from geodeonbar.synthui import SynthWindow

root = tk.Tk()
got = []
w = SynthWindow(root, 1.0, alpha=0.8, topmost=True, on_prefs=lambda a, t: got.append((a, t)))
root.update()
assert w.lb.size() > 50
w.alpha.set(0.95)
w._apply()
assert got and got[-1] == (0.95, True), got
w.q.set("진혼")
root.update()
assert w.lb.size() >= 1 and "진혼" in w.lb.get(0)
txt = w.txt.get("1.0", "end")
assert "조합식" in txt and "재에서 재로" in txt and "화상 횟수 6" in txt, txt
w.q.set("zzzz없음")
root.update()
assert "없어요" in w.txt.get("1.0", "end")
w.q.set("")
w.kw.set("출혈")
w.refresh()
assert w.lb.size() >= 1
w.lb.selection_clear(0, "end")
w.lb.selection_set(0)
w.show()
w.q.set("")
w.kw.set("전체")
w.refresh()
root.update()
assert w.sb1.lo == 0.0 and w.sb1.hi < 1.0  # 목록이 길면 스크롤바 손잡이가 생긴다
w.sb1._press(type("E", (), {"y": w.sb1.winfo_height() - 3})())  # 홈 아래쪽을 누르면 한 쪽 내려간다
root.update()
assert w.sb1.lo > 0.0, w.sb1.lo
# 먹은 기프트 자동 검색: 직접 검색 중이 아닐 때만 따라간다
w.q.set("")
root.update()
assert w.follow("진혼") and w.q.get() == "진혼" and w._manual is False
w.q.set("화상")  # 사람이 친 글자 (직접 검색)
assert w._manual is True and w.follow("출혈") is False and w.q.get() == "화상"
w.q.set("")  # 비우면 다시 따라간다
assert w._manual is False and w.follow("출혈") and w.q.get() == "출혈"
print("synth follow ok")
w.close()
assert not w.alive()
print("ok")
