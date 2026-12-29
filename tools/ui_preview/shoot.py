import sys, pathlib, tempfile, json, tkinter as tk
from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from PIL import ImageGrab
from geodeonbar.jeonggaui import JeonggaWindow
import jeongga_preview as P

def state(full):
    st = {"targets": [
        {"sinner": "파우스트", "kind": "3성 인격", "persona": "검지 수행자:[쪽지]", "grade": ""},
        {"sinner": "파우스트", "kind": "3성 인격", "persona": "로보토미 E.G.O:: 후회", "grade": ""},
        {"sinner": "이상", "kind": "3성 인격", "persona": "", "grade": ""}],
        "owned": {"파우스트": "300", "이상": "120"}, "boxes": 4, "remain": 3, "mode": "하드 몰아서" if False else "일반"}
    if full:
        st.update({"level": "27", "xp": "4", "paid": "paid"})
    return st

def shoot(kind, full, size, out, scroll=0.0):
    from geodeonbar import jeongga as J
    st = state(full); st["mode"] = J.MODES[0]
    pth = pathlib.Path(tempfile.mkdtemp()) / "j.json"; pth.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    root = tk.Tk(); root.geometry("10x10+1300+0")
    cls = JeonggaWindow if kind == "old" else P.Preview
    kw = {"size": size} if kind == "new" else {}
    w = cls(root, pth, 1.0, **kw)
    w.win.geometry(f"{size[0]}x{size[1]}+0+0"); w.win.lift()
    for _ in range(14): root.update(); root.update_idletasks()
    if scroll:
        sc = w.sc
        sc.cv.yview_moveto(scroll)
        for _ in range(6): root.update(); root.update_idletasks()
    ImageGrab.grab((0, 0, size[0], size[1])).save(out)
    root.destroy()

kind, full, W, H, out = sys.argv[1], sys.argv[2] == "1", int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
shoot(kind, full, (W, H), out, float(sys.argv[6]) if len(sys.argv) > 6 else 0.0)
