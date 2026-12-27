"""기프트 도감: 창을 키우면 글자·행 높이·그림이 같이 커지고, 처음 크기로 돌리면 원래대로 돌아온다."""
import pathlib, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import tkinter as tk
from geodeonbar.synthui import SynthWindow

root = tk.Tk(); root.withdraw()
w = SynthWindow(root, 1.0)
def pump(t=0.4):
    e = time.time() + t
    while time.time() < e:
        root.update(); time.sleep(0.01)
pump()
base_fs, base_fb, base_row = w.fs, w.fb, w.lb.row_h
assert w._zoom == 1.0
assert SynthWindow.zoom_for(100, 100, (880, 620)) == 1.0 and SynthWindow.zoom_for(5000, 5000, (880, 620)) == 2.4
w.win.geometry("1760x1240+0+0"); pump(0.8)
print("zoom", w._zoom, "fs", base_fs, "->", w.fs, "row", base_row, "->", w.lb.row_h)
assert w._zoom >= 1.9 and w.fs >= base_fs * 1.8 and w.fb > base_fb and w.lb.row_h > base_row * 1.8
assert int(w._f_eff.cget("size")) == w.fb
assert w.txt.winfo_height() > 0
w.win.geometry("880x620+0+0"); pump(0.8)
assert w._zoom == 1.0 and w.fs == base_fs and w.lb.row_h == base_row
w.close(); root.destroy(); print("OK")
