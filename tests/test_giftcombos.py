"""기프트 도감 '함께 쓰는 조합' 데이터"""
import pathlib

from geodeonbar import giftcatalog, giftcombos
from geodeonbar.repository import PackRepository

ROOT = pathlib.Path(__file__).resolve().parent.parent
ROWS = giftcatalog.from_repo(PackRepository(ROOT / "LimbusOverlay"))
NAMES = {giftcatalog._key(r["name"]) for r in ROWS}


def test_every_gift_exists_in_catalog():
    assert len(giftcombos.COMBOS) == 4
    for c in giftcombos.COMBOS:
        for m in giftcombos.members(c):
            assert giftcatalog._key(m) in NAMES, m


def test_any_member_opens_same_combo():
    for n in ("폭우", "녹아내린 눈알", "진실의 종"):
        assert [c.title for c in giftcombos.combos_of(n)] == ["적 공격 레벨 -5"], n
    for n in ("피뢰침", "충전식 장갑", "야간투시경"):
        assert [c.title for c in giftcombos.combos_of(n)] == ["공격 레벨 +5"], n
    for n in ("네뷸라이저", "네잎클로버", "명경지수"):
        assert [c.title for c in giftcombos.combos_of(n)] == ["첫 턴 호흡 보충과 공격 레벨 +15"], n
    assert giftcombos.combos_of("만년 화롯불") == []


def test_two_kang_marks_and_extras():
    two = {c.title: {g for g, t in c.gifts if t} for c in giftcombos.COMBOS}
    assert two["공격 레벨 +5"] == {"피뢰침", "충전식 장갑"}
    assert two["첫 턴 호흡 보충과 공격 레벨 +15"] == {"네뷸라이저", "명경지수"}
    assert two["적 공격 레벨 -5"] == {"폭우"}
    c = giftcombos.COMBOS[2]
    assert [g for g, _ in c.gifts] == ["폭우", "녹아내린 눈알"] and c.extras == (("진실의 종", "적에게 취약 2 부여", False),)
    assert len(giftcombos.COMBOS[1].effects) == 2  # 호흡 보충 / 공격 레벨 +15 를 두 줄로


def test_single_recommendation():
    c = giftcombos.COMBOS[3]
    assert c.single and c.title == "턴 시작 시 신속·기본 위력 증가" and c.keyword == "파열" and c.target == "편성 1~3번 인격"
    assert "파열 부여" not in c.reason and "합 승리" not in c.reason  # 조건은 스킬 종류별 첫 사용뿐
    assert "스킬 종류별 첫 사용" in c.reason and "신속 3과 기본 위력 증가 3" in c.reason
    assert [x.title for x in giftcombos.combos_of("생강꽃, 안경 그리고 전해진 편지")] == [c.title]
    assert giftcombos.combos_of("생강꽃 가지") == [] and giftcombos.combos_of("부치지 못한 편지") == []  # 재료에는 붙이지 않는다
