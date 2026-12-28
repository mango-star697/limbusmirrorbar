"""진단 파일 삭제 (xvfb-run -a python tests/ui_diag_delete_smoke.py):
파일이 없으면 확인창 없이 안내만, 있으면 개수를 보여 주고 취소가 기본, 삭제를 누르면 지운다. 판 기록은 건드리지 않는다."""
import pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tkinter import messagebox
from geodeonbar import ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
app = ui.App(PackRepository(ROOT / "LimbusOverlay"), Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
app.root.update()
infos = []
messagebox.showinfo = lambda t, m, **k: infos.append(m)
diag = app.worker.diag_dir
# 1) 없으면 확인창 없이 안내
shown = []
app._confirm_delete = lambda t, m: shown.append(m) or False
app._clear_cache()
assert infos[-1] == "삭제할 진단 파일이 없어요" and not shown
# 2) 있으면 개수 + 취소하면 그대로
(diag / "acquire").mkdir(parents=True, exist_ok=True)
for n in ("a_frame.png", "a_ocr.txt", "acquire/acq_1.png", "acquire/acq_1.txt"):
    (diag / n).write_text("x")
app._clear_cache()
assert shown and shown[-1] == "저장된 진단 화면과 기프트 획득 인식 자료 4개를 삭제할까요?", shown
assert sum(1 for f in diag.rglob("*") if f.is_file()) == 4
# 3) 삭제 -> 지움
app._confirm_delete = lambda t, m: True
app._clear_cache()
assert sum(1 for f in diag.rglob("*") if f.is_file()) == 0 and "4개" in infos[-1]
# 4) 이번 판 기록 지우기는 진단 파일을 건드리지 않는다
(diag / "acquire" / "acq_2.txt").write_text("x")
messagebox.askyesno = lambda *a, **k: True
app._route_clear()
assert (diag / "acquire" / "acq_2.txt").exists()
# 5) 실제 확인창: 기본 취소 (Enter -> 취소), 삭제 버튼 -> True
del app._confirm_delete
app.root.after(200, lambda: [w for w in app.root.winfo_children() if w.winfo_class() == "Toplevel"][-1].event_generate("<Return>"))
assert app._confirm_delete("t", "m") is False
def press_delete():
    top = [w for w in app.root.winfo_children() if w.winfo_class() == "Toplevel"][-1]
    row = [c for c in top.winfo_children() if c.winfo_class() == "Frame"][0]
    btns = row.winfo_children()
    assert len(btns) == 2
    assert btns[0].cget("text") == "취소" and btns[1].cget("text") == "삭제"
    btns[1].invoke()
app.root.after(200, press_delete)
assert app._confirm_delete("t", "m") is True
print("diag delete ok")
