"""익스트림 테마팩 보스 기프트 19개: 효과 · 강화 여부 · 얻는 팩 · 전용 키워드"""
import pathlib
import re

from geodeonbar import extremedata, giftcatalog
from geodeonbar.repository import PackRepository

ROOT = pathlib.Path(__file__).resolve().parent.parent
ROWS = giftcatalog.from_repo(PackRepository(ROOT / "LimbusOverlay"))
BY = {giftcatalog._key(r["name"]): r for r in ROWS}


def row(n):
    return BY[giftcatalog._key(n)]


def test_all_filled():
    assert len(extremedata.EXTREME_GIFTS) == 19
    for n, v in extremedata.EXTREME_GIFTS.items():
        r = row(n)
        assert r["effect"].strip() and r["pack"] == v["pack"] and r["grade"] == v["grade"] == 4 and r["enh"] == "불가", n
        assert {k[0] for k in v["kw"]} <= {k[0] for k in r["kw"]}, n
        assert r.get("extreme") and not re.search(r"\{\{\{|\}\}\}|\[\[|'''|\|\||\[br\]|\[\*|<keepall>", v["effect"] + "".join(k[1] for k in v["kw"])), n


def test_four_empty_ones():
    for n, pack in (("불완전한 예지안", "거미집 : 엄지"), ("작품이 된 마에스트로 링", "거미집 : 약지"), ("남겨진 신탁", "거미집 : 검지"), ("앙갚음 장부 : 번외", "거미집 : 중지")):
        r = row(n)
        assert r["pack"] == pack and r["effect"] and r["kind"] == "일반", n
    r = row("불완전한 예지안")
    assert r["effect"].startswith("[편성 1번 인격 전용 효과]") and "합 승리 시 메인 타겟에게 진동 - 작열로 진폭 변환하고, 진동 폭발." in r["effect"]
    assert [k[0] for k in r["kw"]] == ["순간의 예지"] and "수치 1당, 합 위력 +2" in r["kw"][0][1]
    assert "파괴 불가 코인의 피해량 +25%" in row("남겨진 신탁")["effect"]


def test_existing_values_kept():
    assert [k[0] for k in row("꼬미의 작은 선물")["kw"]] == ["비상용 사탕", "빛나는 포만감", "배고픔"]
    assert row("불타는 운명")["effect"].startswith("화상 위력 최댓값 +30")
    assert row("회전 목마 모형")["pack"] == "축복의 카니발"
