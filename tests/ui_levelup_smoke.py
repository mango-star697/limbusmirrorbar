import pathlib, sys, tkinter as tk
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from geodeonbar.levelupui import LevelUpWindow

root = tk.Tk()
w = LevelUpWindow(root, 1.0)
root.update()
w.cur.set("60"); w.tgt.set("65"); w.exp.set("0")
for v, n in zip(w.own, (0, 31, 66, 237)):
    v.set(str(n))
w.compute()
assert "48,960" in w.lines.get() and w.head.get() == "목표 레벨 달성 가능", (w.head.get(), w.lines.get())
assert "IV 17장" in w.lines.get() or "IV 16장" in w.lines.get()
w.own[3].set("1"); w.own[2].set("0"); w.own[1].set("0"); w.compute()
assert "부족" in w.head.get() and "부족한 경험치" in w.lines.get()
w.cur.set("65"); w.exp.set("3"); w.compute()
assert "최대 레벨" in w.lines.get()
w.cur.set("abc"); w.compute()
assert "정수" in w.lines.get()
w.cur.set("50"); w.tgt.set("65"); root.update()
p = w.pills[0]
p.toggle(); root.update()
assert p._pop is not None
p._pop.winfo_children()[0].selection_clear(0, "end"); p._pop.winfo_children()[0].selection_set(9); p._pick(p._pop.winfo_children()[0])
assert w.cur.get() == "10" and p._pop is None and "10레벨" in w.lines.get()
# 숫자 직접 입력 · 휠
p.entry.focus_set(); root.update()
p.ev.set("42"); p._typed(); assert w.cur.get() == "42"
p.ev.set("999"); p._commit(); assert w.cur.get() == "65" and p.ev.get() == "65"
p.ev.set("abc"); p._commit(); assert p.ev.get() == "65"
p._step(-1); assert w.cur.get() == "64"
p._step(1); p._step(1); assert w.cur.get() == "65"
w.schedule(); root.update(); root.after(300, root.quit); root.mainloop()
w.reset(); assert w.cur.get() == "1" and w.tgt.get() == "65" and w.mode.get() == "waste"
w.close(); root.destroy(); print("OK")
