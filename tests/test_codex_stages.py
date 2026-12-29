"""기프트 도감: 효과 글의 강화 단계 구분 + '조건에 맞는 인격 보기' 링크 기준"""
import pathlib

import pytest

from geodeonbar import effectstages, giftcatalog, persondata
from geodeonbar.repository import PackRepository

ROOT = pathlib.Path(__file__).resolve().parent.parent
ROWS = giftcatalog.from_repo(PackRepository(ROOT / "LimbusOverlay"))
BY = {r["name"]: r for r in ROWS}


def test_split_butler():
    st = effectstages.split_stages(BY["버틀러식 포박술"]["effect"])
    assert [k for k, _ in st] == ["기본", "1강화", "2강화"]
    assert "속박 1 부여" in st[0][1] and "속박 2" not in st[0][1]
    assert "피해량 +7.5%" in st[0][1] and "피해량 +10%" in st[1][1] and "피해량 +12.5%" in st[2][1]  # 수치와 + 는 원문 그대로
    assert not any("* " in b or b.strip().startswith("*") for _, b in st)


def test_marker_only_when_whole_line():
    t = "* 기본 효과\n피해량 +7.5%\n공격 시 * + 표시\n* +\n피해량 +10%\n+"
    st = effectstages.split_stages(t)
    assert [k for k, _ in st] == ["기본", "1강화"]
    assert "공격 시 * + 표시" in st[0][1] and st[1][1].endswith("+")
    plain = effectstages.plain_text(t)
    assert "피해량 +7.5%" in plain and "공격 시 * + 표시" in plain and "* 기본 효과" not in plain and "\n* +\n" not in "\n" + plain + "\n"


def test_single_or_empty_stage_has_no_tabs():
    assert effectstages.split_stages("효과 하나") is None
    assert effectstages.split_stages("* 기본 효과\n설명 하나") is None
    assert effectstages.split_stages("* 기본 효과\n설명\n* +\n  \n* ++\n") is None  # 설명이 있는 단계가 하나뿐
    st = effectstages.split_stages("* 기본 효과\n설명\n* +\n\n* ++\n강한 설명")
    assert [k for k, _ in st] == ["기본", "2강화"]  # 설명이 없는 단계는 빼고 이름은 원래 단계대로


def test_all_marked_gifts_split():
    marked = [r for r in ROWS if "* 기본 효과" in (r["effect"] or "")]
    assert len(marked) >= 46
    for r in marked:
        st = effectstages.split_stages(r["effect"])
        assert st and st[0][0] == "기본", r["name"]
        assert all("* 기본 효과" not in b and "\n* +" not in "\n" + b for _, b in st), r["name"]
    assert not [r for r in ROWS if "* 기본 효과" not in (r["effect"] or "") and effectstages.split_stages(r["effect"])]


@pytest.mark.parametrize("name,cond", [
    ("치성", "출혈"),  # 출혈 부여 공격 스킬을 보유한 인격 5인 이상
    ("복주머니", "호흡"),
    ("데스페라도", "탄환 획득·소모"),
    ("C형 정리 요원 장비 세트", "충전"),  # 편성된 수
    ("거대한 선물 보따리", None),  # 호흡은 아군에게 부여하는 효과
    ("혈염도", None),  # 인격이 자기 화상을 얻는 효과
    ("거울 속의 꽃", None),  # 파열, 호흡 : 키워드가 둘이라 한 목록으로 보여 줄 수 없다
    ("황홀경", "파열"),  # 파열 인격 목록이 생겨 링크가 붙는다
    ("이전칠자", "파열"),
    ("수술용 메스", None),  # 참격 공격 스킬 보유 인격 (목록 없음)
    ("장관", None),  # 소속 조건
])
def test_persona_link_condition(name, cond):
    r = BY[name]
    got = persondata.condition_of_gift(r["name"]) or persondata.condition_from_effect(r["effect"])
    assert got == cond, (name, got)


def test_every_link_has_a_member_list():
    for r in ROWS:
        c = persondata.condition_from_effect(r["effect"] or "")
        if c:
            assert persondata.members(c), r["name"]


def test_formation_condition():
    f = persondata.formation_condition
    assert f(BY["치성"]["effect"]) == ("출혈", 5)
    assert f(BY["이전칠자"]["effect"]) == ("파열", 5)  # 파열 인격 목록은 아직 없지만 조건은 보인다
    assert persondata.condition_from_effect(BY["이전칠자"]["effect"]) == "파열"
    for n in ("거대한 선물 보따리", "혈염도", "수술용 메스", "만년 화롯불"):
        assert f(BY[n]["effect"]) is None, n
    n = [r["name"] for r in ROWS if f(r["effect"] or "")]
    assert "치성" in n and "이전칠자" in n and all(f(BY[x]["effect"])[1] >= 1 for x in n)
