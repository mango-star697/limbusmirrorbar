"""팩 기록 탭 (xvfb-run -a python tests/ui_route_smoke.py)"""
import pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings
from geodeonbar.worker import Msg


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
repo = PackRepository(ROOT / "LimbusOverlay")
app = ui.App(repo, Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
cmds = []
app.worker.command = lambda *a, **k: cmds.append(a)
app.routes.confirm = 1
app.root.update()
packs = [p for p in repo.packs if p.gifts][:6]
for i, p in enumerate(packs[:3], start=1):
    app._handle(Msg("status", f"화면 대기 중  |  {i}층 · {p.pack_name} (보유 0개)", payload=(i, p.pack_id)))
app.root.update()
assert sorted(app.routes.current) == [1, 2, 3]
assert app.floor_var.get() == "3층"
app.tabs.select("deck"); app.root.update()
txt = app.route_list.get(0, "end")
assert packs[0].pack_name in txt[0] and packs[2].pack_name in txt[2] and txt[3].strip().endswith("-"), txt
# 덱으로 저장
app._route_to_deck(); app.root.update()
assert len(app.decks.decks) == 1 and len(app.decks.decks[0].packs) == 3, app.route_msg.get()
# 새 판 시작 -> 지난 판으로
app._new_run(); app.root.update()
assert app.routes.current == {} and len(app.routes.history) == 1
assert len(app.route_combo.cget("values")) == 2
app.route_combo.current(1); app._render_route()
assert packs[1].pack_name in app.route_list.get(1)
# 탐사 완료 화면 -> 보관
app._handle(Msg("status", f"x  |  1층 · {packs[3].pack_name} (보유 0개)", payload=(1, packs[3].pack_id)))
app._handle(Msg("run_event", "end", payload=0.0))
assert app.routes.current == {} and len(app.routes.history) == 2
asked = []
ui.messagebox.askyesno = lambda *a, **k: (asked.append(a), False)[1]  # 아니오 -> 기록은 그대로
before = dict(app.routes.current), list(app.routes.history)
app._route_clear(); app.root.update()
assert asked and "삭제" in asked[0][0] and (dict(app.routes.current), list(app.routes.history)) == before
ui.messagebox.askyesno = lambda *a, **k: True  # 예 -> 지워진다
app._route_clear(); app.root.update()
assert app.route_msg.get() == "이번 판 기록을 지웠어요"
# 직접 정지 -> 새 판 자동 시작
cmds.clear()
app._handle(Msg("status", f"x  |  1층 · {packs[4].pack_name} (보유 0개)", payload=(1, packs[4].pack_id)))
app.stopwatch.start(); app.root.update()
# 일시정지 버튼(toggle)은 판을 끝내는 게 아니다 -> 새 판으로 넘어가지 않는다
app.stopwatch.toggle(); app.root.update()
assert app.stopwatch.sw.paused and ("reset",) not in cmds and app.routes.current, cmds
# 정지 버튼(stop)을 눌러야 새 판이 자동으로 시작된다
app.stopwatch.stop_btn.invoke(); app.root.update()
assert ("reset",) in cmds and app.routes.current == {} and "새 판을 자동으로" in app.info_var.get(), (cmds, app.info_var.get())
# 화면 인식 종료 -> 새 판 자동 시작 (스톱워치가 켜져 있지 않아도)
cmds.clear()
app._handle(Msg("run_event", "end", payload=0.0))
assert ("reset",) in cmds
# 설정을 끄면 reset 은 안 보내고 기록 보관만
app.auto_new_chk.invoke(); app.root.update()
assert app.settings.auto_new_run is False
cmds.clear()
app._handle(Msg("status", f"x  |  1층 · {packs[5].pack_name} (보유 0개)", payload=(1, packs[5].pack_id)))
app.stopwatch.start(); app.stopwatch.stop_btn.invoke(); app.root.update()
assert cmds == [] and app.routes.current == {} and len(app.routes.history) >= 1
print("route ui ok")
app.root.destroy()
