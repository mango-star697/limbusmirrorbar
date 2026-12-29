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
for n in [persondata.NAMES[p] for p in persondata.members("탄환 획득·소모")]:
    assert n in t, n
assert t.count("LCCB 대리") == 2  # 료슈, 이스마엘 각각
assert "조건부 진동 ※ 엄숙한 애도 E.G.O 2해석 이상 장착 시" in t and "조건 확인 필요" not in t and "—" not in t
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
# 출혈 기프트에서도 인격 보기: 검계 우두머리가 장착 조건과 함께 나온다
w.kw.set("전체"); w.q.set("치성"); w._q_refresh(); pump(0.3)  # 효과에 '출혈 부여 공격 스킬 보유 인격 5인 이상'이 있는 기프트
assert w.shown and w.shown[0]["name"] == "치성" and w.shown[0]["keyword"] == "출혈", w.shown[:1]
w.lb.selection_set(0); w.show(); pump(0.1)
assert "조건에 맞는 인격 보기" in w.txt.get("1.0", "end")
name = w.shown[0]["name"]
w._link_persona(); pump(0.3)
t = w.txt.get("1.0", "end")
assert f"← {name} 기프트로 돌아가기" in t
line = [l for l in t.splitlines() if l.startswith("검계 우두머리")][0]
assert "호흡" in line and "조건부 출혈 ※ 착영휘도[着影揮刀] E.G.O 2해석 이상 장착 시" in line and "조건 확인 필요" not in line, line
assert "로보토미 E.G.O::호넷【변조】" in t  # 기본 키워드 출혈 인격도 나온다
assert "수감자 12명, 인격 58개" in t, t[:300]
assert t.count("중지 작은 아우") == 3 and t.count("흑운회 와카슈") == 4 and t.count("LCB 수감자") == 2
assert "N사 E.G.O::경멸, 경외" in t and "료.고.파. 주방장" in t and "적안·참회" in t
w.back_to_gift(); pump(0.3)
assert w.mode == "gift" and w.shown[w.lb.curselection()[0]]["name"] == name
# 화상: 수감자 12명 인격 29개, 같은 이름은 수감자별로 따로
w.set_mode("persona", "화상"); pump(0.3)
t = w.txt.get("1.0", "end")
assert "수감자 12명, 인격 29개" in t, t[:300]
assert t.count("새벽 사무소 해결사") == 2 and t.count("남부 리우 협회 4과") == 3  # 료슈, 이스마엘, 로쟈(부장 포함 부분 일치)
assert str(w.txt.tag_cget("kw_화상", "foreground")).upper() == synthui.KW_COLOR["화상"].upper() == "#FF9898"
assert str(w.txt.tag_cget("kw_출혈", "foreground")).upper() == "#FFB56B"
# 진동 47 · 침잠 32, 엄숙한 애도는 진동에서 조건부
w.set_mode("persona", "진동"); pump(0.3)
t = w.txt.get("1.0", "end")
assert "수감자 12명, 인격 47개" in t, t[:200]
line = [l for l in t.splitlines() if l.startswith("로보토미 E.G.O::엄숙한 애도")][0]
assert "조건부 진동 ※ 엄숙한 애도 E.G.O 2해석 이상 장착 시" in line, line
assert t.count("로보토미 E.G.O::잔향·외로움") == 1
w.set_mode("persona", "침잠"); pump(0.3)
t = w.txt.get("1.0", "end")
assert "수감자 12명, 인격 32개" in t, t[:200]
line = [l for l in t.splitlines() if l.startswith("로보토미 E.G.O::엄숙한 애도")][0]
assert "조건부" not in line and "침잠" in line, line
assert t.count("로보토미 E.G.O::잔향·외로움") == 1
for kw, cnt in (("호흡", 47), ("충전", 35)):
    w.set_mode("persona", kw); pump(0.3)
    t = w.txt.get("1.0", "end")
    assert f"수감자 12명, 인격 {cnt}개" in t, (kw, t[:200])
assert str(w.txt.tag_cget("kw_호흡", "foreground")).upper() == "#91B9FF"
assert str(w.txt.tag_cget("kw_충전", "foreground")).upper() == "#D4A6EF"
w.set_mode("persona", "호흡"); pump(0.3)
line = [l for l in w.txt.get("1.0", "end").splitlines() if l.startswith("검계 우두머리")][0]
assert "조건부" not in line and "호흡" in line, line
# 탄환 목록에서는 검계 우두머리가 빠진다
w.set_mode("persona", "탄환 획득·소모"); pump(0.3)
assert "검계 우두머리" not in w.txt.get("1.0", "end") and "인격 14개" in w.txt.get("1.0", "end")
print("OK")
