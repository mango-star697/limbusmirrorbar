"""시작 가호 카드 요약 · 수정 버튼 · 시간 읽기 전용 확인 (xvfb-run -a python tests/ui_bless_card_smoke.py)"""
import pathlib, sys, tempfile, time
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import blessings as BL, ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings
from geodeonbar.sharecode import PackRef

assert BL.summary([0] * 10) == "모든 가호 기본" and BL.summary([1] * 10) == "모든 가호 1강화" and BL.summary([2] * 10) == "모든 가호 2강화"
assert BL.summary([2] * 9 + [1]) == "" and BL.summary([2, 2]) == "" and BL.summary([]) == ""


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
repo = PackRepository(ROOT / "LimbusOverlay")
app = ui.App(repo, Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
app.open_routes(); app.root.update()
w = app._route_win


def texts(widget, out):
    for c in widget.winfo_children():
        if c.winfo_class() == "Label":
            out.append(c.cget("text"))
        texts(c, out)
    return out


r = app.routes
r.set_run_blessings([2] * 10); w.render(); app.root.update()
t = texts(w.inner, [])
assert "모든 가호 2강화" in t and "시작 가호" in t and "시작 가호 (눌러서 고치기)" not in t, t
assert w._bless_btn.cget("text") == "수정"
w._bless_btn.invoke(); app.root.update()
assert w._bless_edit is True, "수정 버튼을 누르면 기존 편집창이 열려야 한다"
w._bless_edit = False
r.set_run_blessings([2, 2, 1, 0, 0, 0, 0, 0, 0, 0]); w.render(); app.root.update()
t = texts(w.inner, [])
assert any("시작의 별 2강" in x and "성간여행 1강" in x and "나머지 노강" in x for x in t), t
assert r.run_blessings[:3] == [2, 2, 1], "저장값은 가호별 단계 그대로"
# 본문을 눌러도 열린다
body = [c for c in w.inner.winfo_children()[0].winfo_children() if c.winfo_class() == "Label" and "시작의 별" in c.cget("text")][0]
body.event_generate("<Button-1>"); app.root.update()
assert w._bless_edit is True
w._bless_edit = False

# 시간: 읽기 전용, 저장해도 보존
pk = repo.packs[0]
r.set_floor_pack(1, PackRef(pk.pack_id, pk.pack_name)); r.set_floor_pack(2, PackRef(repo.packs[1].pack_id, repo.packs[1].pack_name))
now = time.time()
r.times[1], r.times[2] = now - 300, now - 200
w.render(); w._edit(1); app.root.update()
t = texts(w._box, [])
assert "이 층 소요 시간" in t and "1:40" in t and "걸린 시간" not in t, t
before = dict(r.times)
w.editing = 1
import tkinter as tk
saved = [c for c in w._box.winfo_children()]
# 저장 버튼 찾아 누르기
def find(wd, text):
    for c in wd.winfo_children():
        if c.winfo_class() == "Button" and c.cget("text") == text:
            return c
        f = find(c, text)
        if f:
            return f
btn = find(w._box, "저장"); assert btn, "저장 버튼"
btn.invoke(); app.root.update()
assert r.times == before, (r.times, before)
w._edit(2); app.root.update()
assert "미측정" in texts(w._box, []) or "이 층 소요 시간" in texts(w._box, [])
print("bless card ok")
