"""도감: 기프트/인격 탭, 탄환 획득·소모 14개 인격(수감자 10명), 데스페라도 -> 인격 보기 -> 뒤로 가면 데스페라도
(xvfb-run -a -s "-screen 0 1366x900x24" python tests/ui_codex_persona_smoke.py)"""
import pathlib, sys, tempfile, time
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import ui, synthui, persondata
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
app = ui.App(PackRepository(ROOT / "LimbusOverlay"), Settings(path=d / "s.json"), lambda: Dummy(), lambda: Dummy(), d)
app.open_synth(); app.root.update()
w = app._synth_win


def pump(sec=0.3):
    end = time.time() + sec
    while time.time() < end:
        app.root.update(); time.sleep(0.01)


assert w.win.title() == "도감"
w.q.set("데스페라도"); w._q_refresh(); pump(0.4)
txt = w.txt.get("1.0", "end")
assert "조건에 맞는 인격 보기" in txt, txt[:200]
assert w.txt.tag_ranges("persona_link")
assert "탄환" not in w.txt.get("1.0", "1.end")  # 키워드(관통)는 기프트 쪽 그대로
w._link_persona(); pump(0.4)  # 링크 누르기
assert w.mode == "persona"
t = w.txt.get("1.0", "end")
assert "← 데스페라도 기프트로 돌아가기" in t, t[:200]
assert "수감자 10명, 인격 14개" in t, t[:300]
for n in persondata.NAMES.values():
    assert n in t, n
assert t.count("LCCB 대리") == 2  # 료슈, 이스마엘 각각
assert "조건부 진동 — 엄숙한 애도 E.G.O 2해석 이상 장착 시" in t and "조건 확인 필요" in t
assert not [l for l in t.splitlines() if "·" in l.replace("잔향·외로움", "").replace("탄환 획득·소모", "")]  # 우리가 덧붙인 가운뎃점은 없다
# 키워드 색: 기프트 도감과 같은 색표
for kw in ("침잠", "진동", "충전", "화상", "출혈", "파열", "호흡"):
    r = w.txt.tag_ranges("kw_" + kw)
    assert r, kw
    assert str(w.txt.tag_cget("kw_" + kw, "foreground")).upper() == synthui.KW_COLOR[kw].upper()
# 뒤로 가기
ranges = w.txt.tag_ranges("back")
w.txt.event_generate("<Button-1>", x=0, y=0)
w.back_to_gift(); pump(0.4)
assert w.mode == "gift" and w.shown[w.lb.curselection()[0]]["name"] == "데스페라도"
assert w.q.get() == "데스페라도"
# 탭 전환: 인격 탭 직접
w.set_mode("persona"); pump(0.3)
assert w.mode == "persona" and "탄환 획득·소모" in w.txt.get("1.0", "end")
assert w.lb.items and str(w.lb.items[0]).startswith("탄환 획득·소모")
w.set_mode("gift"); pump(0.3)
assert w.mode == "gift"
print("OK")
