"""기본 7키워드 기프트(나무위키 문서에서 옮긴 키워드 · 등급 · 강화 여부 · 효과)"""
import pathlib

from geodeonbar import basickwdata, effectstages, giftcatalog
from geodeonbar.repository import PackRepository

ROOT = pathlib.Path(__file__).resolve().parent.parent
ROWS = giftcatalog.from_repo(PackRepository(ROOT / "LimbusOverlay"))
BY = {giftcatalog._key(r["name"]): r for r in ROWS}  # 이름 띄어쓰기가 문서와 달라도 같은 기프트 (만년/만 년 동안 끓는 솥)


def row(name):
    return BY[giftcatalog._key(name)]


def test_all_in_catalog_with_same_keyword():
    assert len(basickwdata.BASIC_GIFTS) == 132
    for n, v in basickwdata.BASIC_GIFTS.items():
        r = row(n)
        assert r["keyword"] == v["sec"], n  # 문서 구역(키워드) = 도감 키워드
        assert r["effect"].strip(), n
        assert r.get("enh") in ("가능", "불가"), n


def test_no_wiki_markup_left():
    import re
    for n, v in basickwdata.BASIC_GIFTS.items():
        assert not re.search(r"\{\{\{|\}\}\}|\[\[|'''|\|\||\[br\]|\[\*|<keepall>|\[include", v["effect"]), n


def test_values():
    a = row("만년 화롯불")
    assert (a["grade"], a["enh"]) == (2, "불가") and a["effect"].startswith("턴 종료 시, 화상 횟수를 3 이상 보유한 적이")
    b = row("불꽃의 편린")
    assert (b["grade"], b["enh"]) == (4, "가능")
    st = effectstages.split_stages(b["effect"])
    assert [k for k, _ in st] == ["기본", "1강화", "2강화"]
    assert "(화상 횟수 최대 5 소모)" in st[0][1] and "(화상 횟수 최대 7 소모)" in st[1][1] and "(화상 횟수 최대 10 소모)" in st[2][1]


def test_synth_effect_kept():
    from geodeonbar.synthdata import SYNTH
    for r in SYNTH:
        assert row(r["name"])["effect"] == r["effect"], r["name"]


def test_enhanceable_gifts_have_stage_tabs():
    for n, v in basickwdata.BASIC_GIFTS.items():
        if v["enh"] == "가능":
            assert effectstages.split_stages(v["effect"]), n  # 강화 가능이면 단계가 나뉘어 있다
        else:
            assert "* 기본 효과" not in v["effect"], n  # 강화 불가인데 단계가 있는 항목은 없다 (억류된 찬송은 원문 오기라 가능으로 고쳤다)
    assert row("억류된 찬송")["enh"] == "가능"


def test_moon_memory_ingredients():
    """달의 기억 재료: 키워드 조각 7종(서로 다른 2종)과 구멍난·바스라진·잘려나간 기억 모두 '합성 재료로 쓰이는 곳'에 나온다"""
    for n in ("업화 조각", "매혹 조각", "타성 조각", "욕망 조각", "잠식 조각", "교만 조각", "마찰 조각", "구멍난 기억", "바스라진 기억", "잘려나간 기억"):
        assert [u["name"] for u in giftcatalog.used_in(n, ROWS)] == ["달의 기억"], n
    assert giftcatalog.used_in("뒤엉킨 뼛조각", ROWS)  # 조각 이름이 들어간 다른 기프트는 따로 (검은 악보 재료)
    assert "달의 기억" not in [u["name"] for u in giftcatalog.used_in("뒤엉킨 뼛조각", ROWS)]
