"""도구 탭 배치·하단 버튼 접기 (xvfb-run -a python tests/ui_tools_tab_smoke.py)"""
import pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import ui, diagsend
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
app = ui.App(PackRepository(ROOT / "LimbusOverlay"), Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
app.root.update()
bar = app._bottom_bar
assert bar.winfo_ismapped()
for k in ("deck", "schema", "tools", "overlay", "tools", "overlay"):
    app._on_tab(k); app.root.update()
    assert bar.winfo_ismapped() == (k == "overlay"), k
# 도구 탭 배치
app._on_tab("tools"); app.root.update()
t = app._tab_frames["tools"]
pos = {}
for w in t.winfo_children():
    gi = w.grid_info()
    if gi:
        txt = w.cget("text") if "text" in w.keys() else ""
        pos[txt] = (int(gi["row"]), int(gi["column"]))
exp = {"데이터 다시 불러오기": (0, 0), "데이터 업데이트": (0, 1), "진단": (1, 0), "버그 제보 ↗": (1, 1),
       "현재 화면 진단 저장": (2, 0), "개선된 거던바 받기": (2, 1), "진단 파일 보내기…": (3, 0), "진단 파일 삭제…": (3, 1)}
for k, v in exp.items():
    assert pos.get(k) == v, (k, pos.get(k))
assert app.diag_note.get() == "진단 파일에는 게임 화면 캡처가 포함됩니다."
# 버그 제보
opened = []
diagsend.open_url = lambda u: opened.append(u) or True
app.bug_link.event_generate("<Button-1>")
assert opened and opened[0] == diagsend.issue_url(ui.__version__)
# 글자 크기 2.0 에서도 안내 줄·삭제 버튼이 겹치지 않는다
app.settings.ui_scale = 2.0
app._apply_ui_scale(); app._on_tab("tools"); app.root.update()
def box(w): return (w.winfo_rooty(), w.winfo_rooty() + w.winfo_height())
rows = {}
for w in t.winfo_children():
    gi = w.grid_info()
    if gi: rows.setdefault(int(gi["row"]), []).append(box(w))
spans = sorted((min(a for a, _ in v), max(b for _, b in v)) for v in rows.values())
for (a1, b1), (a2, b2) in zip(spans, spans[1:]):
    assert b1 <= a2 + 1, (spans)
# 진단 파일 삭제: 전송용 ZIP 도 따로 센다
app.worker.diag_dir = d / "diagnostics"
(app.worker.diag_dir).mkdir(parents=True, exist_ok=True)
(app.worker.diag_dir / "a.png").write_text("x")
(d / (diagsend.ZIP_PREFIX + "0.2.17_x.zip")).write_text("z")
shown = []
app._confirm_delete = lambda ti, m: shown.append(m) or False
app._clear_cache()
assert "진단 화면과 기프트 획득 인식 자료 1개" in shown[-1] and "전송용 진단 ZIP 1개" in shown[-1], shown
print("tools tab ok")
