"""기프트 도감: 강화 단계 탭(기본/1강화/2강화)과 인격 보기 링크 표시 기준
(xvfb-run -a -s "-screen 0 1366x900x24" python tests/ui_codex_stage_smoke.py)"""
import pathlib, sys, tempfile, time
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import ui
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


def pick(name):
    w.kw.set("전체"); w.q.set(name); w._q_refresh(); pump(0.3)
    assert w.shown and w.shown[0]["name"] == name, (name, [x["name"] for x in w.shown[:3]])
    w.lb.selection_clear(0, "end"); w.lb.selection_set(0); w.show(); pump(0.1)
    return w.txt.get("1.0", "end")


def click_tab(n, i):
    """탭 글자를 실제로 눌러 본다 (태그에 걸린 Button-1 바인딩)."""
    r = w.txt.tag_ranges(f"stab{n}_{i}")
    assert r, (n, i)
    x, y, _w, _h = w.txt.bbox(r[0])
    w.txt.event_generate("<Motion>", x=x + 2, y=y + 2); pump(0.05)  # 태그 위에 마우스가 올라와야 눌림이 그 태그로 간다
    w.txt.event_generate("<Button-1>", x=x + 2, y=y + 2)
    pump(0.2)


# 1) 버틀러식 포박술: * 표시는 안 보이고, 처음엔 기본, 탭을 바꾸면 효과 본문만 바뀐다
t = pick("버틀러식 포박술")
assert "* 기본 효과" not in t and "* +" not in t and "* ++" not in t, t
assert " 기본 " in t and " 1강화 " in t and " 2강화 " in t
assert "속박 1 부여" in t and "속박 2 부여" not in t and "피해량 +7.5%" in t
head_before = t.split("효과\n")[0]
click_tab(0, 1); t = w.txt.get("1.0", "end")
assert "속박 2 부여" in t and "속박 1 부여" not in t and "피해량 +10%" in t and "+7.5%" not in t, t
assert t.split("효과\n")[0] == head_before  # 제목·키워드·팩 한정 줄은 그대로
assert str(w.txt.tag_cget("stab0_1", "background")) != str(w.txt.tag_cget("stab0_0", "background"))  # 고른 탭이 표시된다
click_tab(0, 2); t = w.txt.get("1.0", "end")
assert "속박 3 부여" in t and "속박 2 부여" not in t and "피해량 +12.5%" in t
click_tab(0, 0); t = w.txt.get("1.0", "end")
assert "속박 1 부여" in t and "속박 3 부여" not in t and "피해량 +7.5%" in t
# 다른 기프트에 갔다 오면 다시 기본부터
click_tab(0, 2)
t = pick("치성")
assert "기본 " not in t.split("효과\n")[1][:12]
t = pick("버틀러식 포박술")
assert "속박 1 부여" in t and "속박 3 부여" not in t

# 2) 단계가 없는 기프트는 탭이 없다
t = pick("거대한 선물 보따리")
assert not w.txt.tag_ranges("stab") and "기본 " not in t

# 3) 인격 보기 링크: 효과가 인격을 세는 기프트에만, 키워드 줄은 그대로, 빈 줄은 남기지 않는다
t = pick("거대한 선물 보따리")
assert "조건에 맞는 인격 보기" not in t and not w.txt.tag_ranges("persona_link")
lines = t.splitlines()
assert lines[1].strip() == "특수팩" or "호흡" in "\n".join(lines[:6]), lines[:6]
assert "호흡" in "\n".join(lines[:6])  # 키워드 표시는 유지
k = next(i for i, l in enumerate(lines) if l.strip() == "효과")
assert lines[k - 1].strip() and lines[k - 2].strip(), lines[:k + 1]  # 효과 위로 빈 줄이 남지 않는다
t = pick("치성")
assert "조건에 맞는 인격 보기" in t and w.txt.tag_ranges("persona_link")
for name in ("복주머니", "데스페라도"):
    assert "조건에 맞는 인격 보기" in pick(name), name
for name in ("혈염도", "거울 속의 꽃", "수술용 메스"):
    assert "조건에 맞는 인격 보기" not in pick(name), name
# 4) 합성 재료로 쓰이는 곳: 사용처가 없으면 섹션째 숨기고, 있을 때만 보인다
t = pick("버틀러식 포박술")
assert "합성 재료로 쓰이는 곳" not in t and "없어요" not in t and t.rstrip().endswith("피해량 +7.5%"), t[-80:]
from geodeonbar.giftcatalog import used_in
used = next(r for r in w.rows if r.get("kind") != "합성" and used_in(r["name"], w.rows))
t = pick(used["name"])
assert "합성 재료로 쓰이는 곳" in t and used_in(used["name"], w.rows)[0]["name"] in t
print("codex stages ok")
# 5) 합성 기프트 상세에는 재료 효과를 따로 붙이지 않는다 (재료 기프트의 효과는 그 기프트 항목에서 본다)
assert "재료 효과" not in pick("수작")
print("no ingredient effects ok")
# 6) 익스트림 보스 기프트: 빈 칸이던 일반 기프트에도 효과 · 얻는 팩 · 전용 키워드가 나온다
t = pick("불완전한 예지안")
assert "강화 불가" in t and "거미집 : 엄지 한정" in t and "합 승리 시 메인 타겟에게 진동 - 작열로 진폭 변환" in t and "순간의 예지" in t, t
print("extreme ok")

# 7) 함께 쓰는 조합: 어느 기프트에서든 같은 조합, 이름 한 줄 -> 누르면 펼침, 기프트를 누르면 이동, 없는 기프트는 항목 숨김
def click_tag(tag):
    r = w.txt.tag_ranges(tag)
    assert r, tag
    w.txt.see(r[0]); pump(0.1)  # 화면 밖에 있으면 보이는 곳까지 내린다
    x, y, _w, _h = w.txt.bbox(r[0])
    w.txt.event_generate("<Motion>", x=x + 3, y=y + 3); pump(0.05)
    w.txt.event_generate("<Button-1>", x=x + 3, y=y + 3)
    pump(0.25)


for name in ("폭우", "녹아내린 눈알", "진실의 종"):
    t = pick(name)
    assert "함께 쓰는 조합" in t and "적 공격 레벨 -5" in t and "녹아내린 눈알 효과로" not in t, name  # 처음에는 이름 한 줄만
click_tag("cmb0")
t = w.txt.get("1.0", "end")
assert "▾ 적 공격 레벨 -5" in t and "폭우 2강" in t and "녹아내린 눈알 효과로 적 공격 레벨 5 감소" in t, t
assert "녹아내린 눈알 2강" not in t and "진실의 종 2강" not in t  # 2강이 명시된 기프트에만
lines = t.splitlines()
k = next(i for i, l in enumerate(lines) if l.strip() == "추가로 챙기기")
assert "진실의 종" in lines[k + 1] and "적에게 취약 2 부여" in lines[k + 1]
click_tag("cmb0")
assert "▸ 적 공격 레벨 -5" in w.txt.get("1.0", "end") and "추가로 챙기기" not in w.txt.get("1.0", "end")
click_tag("cmb0"); click_tag("cg0_g0")  # 폭우를 눌러 이동
assert w.shown[w.lb.curselection()[0]]["name"] == "폭우" and w.txt.get("1.0", "end").lstrip().startswith(("Ⅱ", "Ⅲ", "Ⅳ", "I", "Ⅰ")) and "폭우" in w.txt.get("1.0", "2.0")
t = pick("명경지수"); click_tag("cmb0"); t = w.txt.get("1.0", "end")
assert "첫 턴부터 호흡 보충" in t and "명경지수 2강 효과로 아군 공격 레벨 15 증가" in t and "네잎클로버 2강" not in t
t = pick("만년 화롯불")
assert "함께 쓰는 조합" not in t
print("combos ok")

# 8) 15층 범용 추천: 완성품 상세에만, 재료(생강꽃 가지 · 부치지 못한 편지)에는 없다. 분류 키워드는 파열 그대로
t = pick("생강꽃, 안경 그리고 전해진 편지")
assert t.splitlines()[1].strip() == "파열" and "15층 범용 추천" in t and "함께 쓰는 조합" not in t and "▸ 턴 시작 시 신속·기본 위력 증가" in t
assert "적용 대상" not in t
click_tag("cmb0"); t = w.txt.get("1.0", "end")
assert "적용 대상  편성 1~3번 인격" in t and "세 종류를 모두 사용하면 턴마다 신속 3과 기본 위력 증가 3을 얻습니다." in t and "한 번씩 사용하면 3단계" in t
for n in ("생강꽃 가지", "부치지 못한 편지"):
    assert "15층 범용 추천" not in pick(n), n
print("recommend ok")

# 9) 편성 조건: 치성 · 이전칠자 둘 다 보이고(링크는 목록이 있는 치성에만, 조건 바로 아래), 편성 제한 없는 기프트는 숨긴다
t = pick("치성").splitlines()
i = t.index("편성 조건: 출혈 인격 5명 이상")
assert t[i + 1] == "조건에 맞는 인격 보기" and t[i - 1].strip()
t = pick("이전칠자").splitlines()
j = t.index("편성 조건: 파열 인격 5명 이상")
assert t[j + 1] == "조건에 맞는 인격 보기"  # 파열 인격 목록이 있으니 조건 바로 아래에 링크
w._link_persona(); pump(0.3)
pt = w.txt.get("1.0", "end")
assert w.mode == "persona" and "수감자 12명, 인격 52개" in pt and "흑수 - 오 필두" in pt and "LCE E.G.O::AEDD" in pt, pt[:200]
w.back_to_gift(); pump(0.3)
t = pick("거대한 선물 보따리")
assert "편성 조건" not in t
print("formation ok")
