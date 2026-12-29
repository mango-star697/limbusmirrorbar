"""덱 메모 스킬 목표 설정 창 (xvfb-run -a python tests/ui_skill_targets_smoke.py)."""
import pathlib, sys, tempfile, time
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import decks as D, formationcode as FC, ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
repo = PackRepository(ROOT / "LimbusOverlay")
app = ui.App(repo, Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
app.open_decks(); app.root.update()
w = app._deck_win


def pump(sec=0.3):
    end = time.time() + sec
    while time.time() < end:
        app.root.update()
        time.sleep(0.01)


w._new(); pump(0.1)
idx = w.idx
assert w.skill_btn.cget("text") == "스킬 목표 설정"
w._skill_open(); pump(0.2)
dlg = w._skill_win
assert dlg.rows == list(range(12)), "편성 코드가 없으면 12명 모두"
assert all(not dlg.on[i] for i in dlg.rows) and dlg.save_btn.cget("state") == "normal"  # 아무것도 안 정하면 그대로 저장 가능(미설정)
# 이상: 설정 -> 3·2·1 로 시작, 3스킬 1 -> 0 (0 은 정한 값)
dlg.cells[0]["set"].invoke(); pump(0.05)
assert [v.get() for v in dlg.vars[0]] == ["3", "2", "1"] and dlg.save_btn.cget("state") == "normal"
dlg.cells[0]["minus"][2].invoke(); pump(0.05)            # 3·2·0 -> 합 5
assert dlg.save_btn.cget("state") == "disabled" and "합이 5" in dlg.msg.get()
dlg.cells[0]["plus"][0].invoke(); pump(0.05)             # 4·2·0
assert dlg.save_btn.cget("state") == "normal" and dlg.result()[0] == (4, 2, 0)
assert str(dlg.cells[0]["plus"][1].cget("state")) == "disabled"  # 합이 6 이면 더 올릴 수 없다
# 숫자 칸 직접 입력: 6, 0, 0
for k, t in enumerate("600"):
    e = dlg.cells[0]["entries"][k]; e.delete(0, "end"); e.insert(0, t)
pump(0.05)
assert dlg.result()[0] == (6, 0, 0) and dlg.save_btn.cget("state") == "normal"
dlg.cells[0]["entries"][0].delete(0, "end"); dlg.cells[0]["entries"][0].insert(0, "9")  # 7 이상은 입력이 안 된다
assert dlg.vars[0][0].get() == ""
dlg.cells[0]["entries"][0].insert(0, "0"); dlg.cells[0]["entries"][2].delete(0, "end"); dlg.cells[0]["entries"][2].insert(0, "6")
pump(0.05)
assert dlg.result()[0] == (0, 0, 6)                      # 0·0·6 도 정상 목표
# 홍루(5): 설정 후 지우기 -> 미설정
dlg.cells[5]["set"].invoke(); dlg.cells[5]["set"].invoke(); pump(0.05)
assert dlg.result()[5] is None
dlg.cells[9]["set"].invoke(); pump(0.05)
dlg.save_btn.invoke(); pump(0.2)
assert not dlg.win.winfo_exists()
sk = w.store.skills(idx)
assert sk[0] == (0, 0, 6) and sk[9] == (3, 2, 1) and sk[5] is None and sum(c is not None for c in sk) == 2
assert w.skill_btn.cget("text") == "스킬 목표 설정 (2명)"
# 저장된 파일에 남는다 (미설정 칸은 null)
st2 = D.DeckStore(w.store.path)
assert st2.decks[idx].skills[0] == (0, 0, 6) and st2.decks[idx].skills[9] == (3, 2, 1) and st2.decks[idx].skills[3] is None

# 편성 코드를 붙이면 편성된 수감자만 보인다. 목표는 수감자 번호에 붙어 있어 순서가 바뀌어도 안 옮겨 간다
f = FC.Formation()
for i in (0, 1, 2):
    f.slots[i].identity = next(iter(FC.identityids.TABLE[i + 1]))
w.store.decks[idx].formation = FC.encode(f); w.store.save(); w.refresh(); pump(0.1)
w._skill_open(); pump(0.2)
dlg = w._skill_win
assert dlg.rows == [0, 1, 2, 9], dlg.rows   # 편성된 0·1·2 와, 편성에 없어도 목표가 정해진 9(오티스... 번호 9)
assert dlg.on[0] and dlg.on[9] and not dlg.on[1]
dlg.win.destroy()
f2 = FC.Formation()
for i in (2, 1, 0):
    f2.slots[i].identity = next(iter(FC.identityids.TABLE[i + 1]))
w.store.set_formation(idx, FC.encode(f2)); pump(0.1)
assert w.store.skills(idx)[0] == (0, 0, 6) and w.store.skills(idx)[2] is None
# 복제하면 목표도 같이, 공유 코드(모바일 GDB3)로 내보내고 가져와도 그대로
w.store.decks[idx].packs = [D.ref_of(p) for p in repo.packs[:3]]
j = w.store.duplicate(idx)
assert w.store.skills(j) == w.store.skills(idx)
code = w.store.export_code(idx, repo)
assert code.startswith("GDB3:")
k = w.store.import_code(code, repo)
assert w.store.skills(k) == w.store.skills(idx)
assert w.store.export_code(k, repo) == code
# 목표가 없는 덱은 예전처럼 짧은 코드
n = w.store.add("무목표"); w.store.decks[n].packs = [D.ref_of(p) for p in repo.packs[:3]]
assert not w.store.export_code(n, repo).startswith("GDB3:") and w.store.skills(n) == []
print("skill targets ok")

# ---- 상점 오버레이 (워커가 알려 주는 상점 진입/이탈) ----
app.decks.set_reco(None)
geo = (100, 50, 1280, 720)
app._on_shop(True, geo); pump(0.1)
assert not app.skill_marks.visible, "추천 덱이 없으면 안 띄운다"
app.decks.reco = idx
app.decks.set_skills(idx, [None] * 12)
app._on_shop(True, geo); pump(0.1)
assert not app.skill_marks.visible, "목표를 정한 수감자가 없으면 안 띄운다"
app.decks.set_skills(idx, [(3, 2, 1)] + [None] * 10 + [(1, 2, 3)])
app._follow_shop(geo, True); pump(0.1)
assert app.skill_marks.visible and app.skill_marks.rect[:2] == (100, 50) and app.skill_marks.rect[2:] == (1280, 720)
key = app._shop_key
app._follow_shop(geo, True)
assert app._shop_key == key  # 같으면 다시 그리지 않는다
app.decks.set_skills(idx, [(0, 0, 6)] + [None] * 11)  # 덱에서 목표를 바꾸면 상점에서도 바로 바뀐다
app._follow_shop(geo, True)
assert app._shop_key != key and app.skill_marks.visible
app._follow_shop(None, False)  # 게임 창이 사라지면 숨긴다
assert not app.skill_marks.visible
app._follow_shop(geo, True); assert app.skill_marks.visible
app._on_shop(False, None); pump(0.1)  # 상점을 나가면 숨긴다
assert not app.skill_marks.visible and not app._shop_on
print("shop overlay ok")
