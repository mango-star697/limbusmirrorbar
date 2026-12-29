"""히든 기프트 4종: 11층부터 어느 팩에서든 후보, 10층까지는 후보에서 제외. 후보에 넣는 것과 획득 확정은 별개."""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from geodeonbar.analyzer import ScreenAnalyzer  # noqa: E402
from geodeonbar.generalgifts import HIDDEN_GIFTS, HIDDEN_PACK  # noqa: E402
from geodeonbar.repository import PackRepository, normalize  # noqa: E402

REPO = PackRepository(ROOT / "LimbusOverlay")
FRAME = Image.open(ROOT / "tests" / "fixtures" / "fusion_acquire.jpg").convert("RGB")


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _no_icon_matching(monkeypatch):
    """이 파일은 이름 읽기 규칙만 본다 (한 장면 사진에 가짜 이름을 붙여 시험하므로 그림 일치는 끈다)."""
    from geodeonbar.panelicon import PanelIconMatcher

    monkeypatch.setattr(PanelIconMatcher, "rank", lambda self, crop: [])
NAMES = [n for _i, n in HIDDEN_GIFTS]


class Ocr:
    def __init__(self, name_text):
        self.name_text = name_text

    def recognize(self, img):
        return "E.G.O 기프트를 획득했습니다." if img.width > 600 else self.name_text


def two_packs():
    ps = [p for p in REPO.packs if p.gifts and 11 in p.floors and normalize(p.pack_name) != normalize(HIDDEN_PACK)]
    assert len(ps) >= 2
    return ps[0], ps[1]


def test_hidden_gifts_are_not_tied_to_any_pack():
    taken = {normalize(g.name) for p in REPO.packs for g in p.gifts}
    for n in NAMES:
        assert normalize(n) not in taken, n  # 뽕.황 을 포함해 어느 팩에도 묶이지 않는다
        assert REPO.is_general(next(g.id for g in REPO.hidden if g.name == n))
        assert REPO.load_gift_icon(next(g for g in REPO.hidden if g.name == n)) is not None  # 아이콘 파일이 있다


def test_hidden_pack_is_the_random_pack_up_to_floor_10():
    pk = next(p for p in REPO.packs if p.pack_name == HIDDEN_PACK)
    assert max(pk.floors) == 10 and 11 not in pk.floors  # 1~10층 히든 팩
    assert [g.name for g in pk.gifts] == ["봉이 인형"]  # 신규 히든 기프트 4종은 여기에 연결하지 않는다


def test_candidate_groups_by_floor():
    assert [g.name for g in REPO.hidden_pool(10)] == ["봉이 인형"]  # 10층까지: 뽕.황 뿐
    assert [g.name for g in REPO.hidden_pool(11)] == NAMES  # 11층부터: 히든 4종뿐
    assert [g.name for g in REPO.hidden_pool(15)] == NAMES
    assert REPO.hidden_pool(None) == []


def test_name_match_candidates_depend_on_floor():
    for n in NAMES:
        for floor in (None, 1, 5, 10):
            assert REPO.match_gift_from_ocr_detail(n, general=True, floor=floor)[0] is None, (n, floor)
        g, kind = REPO.match_gift_from_ocr_detail(n, general=True, floor=11)
        assert g is not None and g.name == n and kind == "exact"


def make(name, pack, floor):
    an = ScreenAnalyzer(REPO, Ocr(name))
    an.hint_pack_ids = frozenset({pack.pack_id})
    an.hint_pack_id = pack.pack_id
    an.hint_floor = floor
    return an


def test_same_hidden_gift_out_at_10_in_at_11_for_two_different_packs():
    a, b = two_packs()
    for n in NAMES:
        for pack in (a, b):
            assert not make(n, pack, 10).analyze_frame(FRAME).route_gifts, (n, pack.pack_name)  # 10층: 후보 아님
            r = make(n, pack, 11).analyze_frame(FRAME)  # 11층: 두 팩 모두에서 후보 -> 이름이 정확하면 확정
            assert {g.name for g in map(REPO.get_gift, r.route_gifts)} == {n}, (n, pack.pack_name)
            assert not r.newly_acquired  # 오버레이(팩 고유) 추적에는 넣지 않는다


def test_entering_floor_11_alone_registers_nothing():
    a, _ = two_packs()
    an = make("", a, 11)  # 팝업은 있는데 이름도 그림도 못 읽는다
    r = an.analyze_frame(FRAME)
    assert not r.route_gifts and not r.newly_acquired


def test_one_jamo_typo_confirms_with_one_frame():
    a, _ = two_packs()
    r = make("통제를 따르세오", a, 11).analyze_frame(FRAME)  # 'ㅛ'->'ㅗ' 자모 하나 차이: 한 장으로 확정
    assert {REPO.get_gift(i).name for i in r.route_gifts} == {"통제를 따르세요"}


def test_weak_name_still_needs_two_frames():
    a, _ = two_packs()
    an = make("통제를 따라세오", a, 11)  # 두 글자가 달라 비슷한 글자(fuzzy)로만 읽힘
    first = an.analyze_frame(FRAME)
    assert not first.route_gifts
    assert {REPO.get_gift(i).name for i in an.analyze_frame(FRAME).route_gifts} == {"통제를 따르세요"}


def test_icon_candidates_depend_on_floor():
    a, _ = two_packs()
    for g in REPO.hidden:
        img = REPO.load_gift_icon(g).convert("RGBA").resize((96, 96))
        slot = Image.new("RGB", (120, 120), (20, 20, 20))
        slot.paste(img, (12, 12), img)
        got = REPO.match_gift_by_icon(slot, pack_hint=a.pack_id, margin=0.02, floor=11)
        assert got is not None and got.name == g.name, g.name
        low = REPO.match_gift_by_icon(slot, pack_hint=a.pack_id, margin=0.02, floor=10)
        assert low is None or low.name != g.name


def test_codex_has_hidden_gift_icons():
    from geodeonbar import egoicons
    for n in NAMES:
        img = egoicons.load(n)
        assert img is not None and img.size == (160, 160), n
        assert egoicons.tier_of(n) == "IV"


def test_hidden_effects_in_codex_keep_coin_power_correction():
    from geodeonbar import giftcatalog
    from geodeonbar.hiddendata import HIDDEN
    rows = {r["name"]: r for r in giftcatalog.from_repo(REPO)}
    for h in HIDDEN:
        r = rows[h["name"]]
        assert r["kind"] == "히든" and r["grade"] == 4 and r["limit"] == "11층 이상" and r["recipe"] == []
        assert r["effect"].startswith("아군의 스킬은 코인 수에 따라 위력 보정을 받는다") and "코인 위력" in r["effect"], h["name"]
    assert "르루주 아군은 잃은 체력 1%마다" in rows["붉은 신의 사복검"]["effect"]  # 나머지 글은 그대로
    assert "스테이지 시작 시 대기 인원을 포함한" in rows["해방된 목소리"]["effect"]


def test_moon_memory_recipe():
    from geodeonbar.synthdata import SYNTH
    from geodeonbar.synthfind import recipe_text, search
    r = next(x for x in SYNTH if x["name"] == "달의 기억")
    assert r["recipe"][1:] == ["구멍난 기억", "바스라진 기억", "잘려나간 기억"]
    assert "하드 강화 상점" in r["limit"]
    assert "키워드 조각 2종" in recipe_text(r, SYNTH)
    assert r in search(SYNTH, "구멍난 기억")
