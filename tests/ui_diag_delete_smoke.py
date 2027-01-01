"""진단 파일 삭제 (xvfb-run -a python tests/ui_diag_delete_smoke.py):
파일이 없으면 확인창 없이 안내만, 있으면 개수를 보여 주고 취소가 기본, 삭제를 누르면 지운다. 판 기록은 건드리지 않는다."""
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
app.root.update()
infos = []
ui.dialogs.notice = lambda p, t, m, **k: infos.append(m)
app.worker.diag_dir = d / "diagnostics"  # 실제 앱처럼 app_dir/diagnostics (ZIP 은 그 바깥 app_dir 에 생긴다)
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
_real_ask = ui.dialogs.ask
ui.dialogs.ask = lambda *a, **k: True
app._route_clear()
ui.dialogs.ask = _real_ask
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

# ---- 진단 ZIP 만들기 ----
import zipfile
from geodeonbar import diagsend, __version__
assert app.diag_note.get() == "진단 파일에는 게임 화면 캡처가 포함됩니다."
for f in list(diag.rglob("*")):
    if f.is_file():
        f.unlink()
# 파일 0개: 창 없이 안내 줄만
asked = []
app._ask = lambda *a, **k: asked.append(a) or False
app._zip_diag()
assert app.diag_note.get() == "묶을 진단 파일이 없어요." and not asked
# 있음 + 취소: ZIP 안 만듦
(diag / "acquire").mkdir(exist_ok=True)
for n in ("a_frame.png", "acquire/acq_1.txt"):
    (diag / n).write_text("x")
opened = []
diagsend.reveal_in_explorer = lambda p: opened.append(("reveal", p)) or True
app._zip_diag()
assert asked and asked[-1][0] == "진단 ZIP 만들기" and "진단 파일 2개를" in asked[-1][1] and asked[-1][2] == "압축하기"
assert not opened and not list(diag.parent.glob("거던바_진단_*.zip")), (diag, opened, list(diag.parent.glob("*.zip")))
# 확인: ZIP -> 탐색기 (메일·웹 페이지는 열지 않는다), 진단 파일은 그대로, ZIP 은 diagnostics 바깥
app._ask = lambda *a, **k: True
app._zip_diag()
z = list(diag.parent.glob("거던바_진단_*.zip"))
assert len(z) == 1 and sorted(zipfile.ZipFile(z[0]).namelist()) == ["a_frame.png", "acquire/acq_1.txt"]
assert [o[0] for o in opened] == ["reveal"] and opened[0][1] == z[0]
assert app.diag_note.get() == "ZIP 파일을 만들었어요. 탐색기에서 확인해 주세요."
assert sum(1 for f in diag.rglob("*") if f.is_file()) == 2
# 다시 만들면 예전 ZIP 은 치워지고 하나만 남는다
import time as _t; _t.sleep(1.1)
opened.clear(); app._zip_diag()
assert len(list(diag.parent.glob("거던바_진단_*.zip"))) == 1
# 실제 안내창: 기본(Enter) = 압축하기, Esc = 취소
del app._ask
app.root.after(150, lambda: [w for w in app.root.winfo_children() if w.winfo_class() == "Toplevel"][-1].event_generate("<Return>"))
assert app._ask("t", "m", "압축하기", True, True) is True
app.root.after(150, lambda: [w for w in app.root.winfo_children() if w.winfo_class() == "Toplevel"][-1].event_generate("<Escape>"))
assert app._ask("t", "m", "압축하기", True, True) is False
print("diag zip ok")
