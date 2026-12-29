"""획득 팝업 확정: 한 글자(자모 하나) 차이 확정, 팝업 그림 겹쳐 보기 확정."""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from geodeonbar import popupart  # noqa: E402
from geodeonbar.analyzer import ScreenAnalyzer  # noqa: E402
from geodeonbar.repository import PackRepository  # noqa: E402

REPO = PackRepository(ROOT / "LimbusOverlay")
FRAME = Image.open(ROOT / "tests" / "fixtures" / "fusion_acquire.jpg").convert("RGB")  # '뜨거운 육즙 다리살' 팝업
NAME = "뜨거운 육즙 다리살"


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _no_panel_icon(monkeypatch):
    """기존 8x8 그림 비교는 끄고, 새 확정 규칙(자모 차이·그림 겹쳐 보기)만 본다."""
    from geodeonbar.panelicon import PanelIconMatcher

    monkeypatch.setattr(PanelIconMatcher, "rank", lambda self, crop: [])


class Ocr:
    def __init__(self, name_text):
        self.name_text = name_text

    def recognize(self, img):
        return "E.G.O 기프트를 획득했습니다." if img.width > 600 else self.name_text


def analyzer(text):
    an = ScreenAnalyzer(REPO, Ocr(text))
    an.hint_pack_ids = frozenset()
    an.hint_pack_id = None
    return an


def gift(name):
    g = REPO.match_gift_from_ocr(name, general=True)
    assert g is not None and g.name == name
    return g


def test_art_score_separates_right_from_wrong_gift():
    box = popupart.art_rect(*FRAME.size)
    right = popupart.score(FRAME, box, REPO.load_gift_icon(gift(NAME)))
    wrong = popupart.score(FRAME, box, REPO.load_gift_icon(gift("사원증")))
    assert right >= popupart.ART_MIN > wrong


def test_one_jamo_typo_confirms_with_one_frame():
    g = gift(NAME)
    assert REPO.is_near_exact(g, "뜨거운 육즙 다리삼")  # 받침 ㄹ -> ㅁ
    r = analyzer("뜨거운 육즙 다리삼").analyze_frame(FRAME)
    assert g.id in (r.newly_acquired | r.route_gifts)
    assert "한 글자" in r.acquire_evidence["method"]


def test_more_wrong_name_confirms_by_matching_art():
    g = gift(NAME)
    text = "뜨거운 욱즙 다리삼"  # 두 글자 틀림: 자모 규칙은 못 쓴다
    got, kind = REPO.match_gift_from_ocr_detail(text, general=True)
    assert got is not None and got.id == g.id and kind == "fuzzy"
    assert not REPO.is_near_exact(g, text)
    r = analyzer(text).analyze_frame(FRAME)
    assert g.id in (r.newly_acquired | r.route_gifts)
    assert "그림 확정" in r.acquire_evidence["method"]


def test_fuzzy_name_with_other_art_is_still_held():
    other = gift("사원증")  # 그림은 '뜨거운 육즙 다리살' 인 팝업
    an = analyzer("사원좋")
    r = an.analyze_frame(FRAME)
    assert other.id not in (r.newly_acquired | r.route_gifts)
    assert "acquire_hold" in an.trace


def test_near_exact_rejects_short_names_and_other_gifts():
    assert not REPO.is_near_exact(gift("사원증"), "사원좋")  # 다섯 글자 미만
    assert not REPO.is_near_exact(gift(NAME), "뜨거운 육즙 다리살 있음")  # 길이가 다르다
