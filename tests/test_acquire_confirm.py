"""획득 팝업 확정 규칙과 근거 이미지: 이름이 명확하면 기록, 근거가 약하면 보류."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from geodeonbar.analyzer import ScreenAnalyzer  # noqa: E402
from geodeonbar.diagnose import save_acquire_evidence  # noqa: E402
from geodeonbar.repository import PackRepository  # noqa: E402

REPO = PackRepository(ROOT / "LimbusOverlay")
FRAME = Image.open(ROOT / "tests" / "fixtures" / "fusion_acquire.jpg").convert("RGB")


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _no_icon_matching(monkeypatch):
    """이 파일은 이름 읽기 규칙만 본다 (한 장면 사진에 가짜 이름을 붙여 시험하므로 그림 일치는 끈다)."""
    from geodeonbar.panelicon import PanelIconMatcher

    monkeypatch.setattr(PanelIconMatcher, "rank", lambda self, crop: [])


class Ocr:
    def __init__(self, name_text):
        self.name_text = name_text

    def recognize(self, img):
        return "E.G.O 기프트를 획득했습니다." if img.width > 600 else self.name_text


def pack_gift(not_in=None):
    for p in REPO.packs:
        if not_in is not None and p.pack_id == not_in:
            continue
        for g in p.gifts:
            if len(g.name.replace(" ", "")) >= 4:
                return p, g
    raise AssertionError


def make(name_text, packs, cur):
    an = ScreenAnalyzer(REPO, Ocr(name_text))
    an.hint_pack_ids = frozenset(packs)
    an.hint_pack_id = cur
    return an


def test_exact_name_of_current_pack_confirms_at_once():
    p, g = pack_gift()
    r = make(g.name, {p.pack_id}, p.pack_id).analyze_frame(FRAME)
    assert g.id in r.newly_acquired
    ev = r.acquire_evidence
    assert ev["raw"] == g.name and ev["method"].startswith("OCR") and ev["kind"] == "exact"
    assert set(ev["rects"]) == {"header", "name", "icon"}


def test_exact_name_of_other_pack_is_held_until_seen_twice():
    cur, _ = pack_gift()
    other, g = pack_gift(not_in=cur.pack_id)
    assert not (REPO.gift_packs(g.id) & {cur.pack_id})
    an = make(g.name, {cur.pack_id}, cur.pack_id)
    assert not an.analyze_frame(FRAME).newly_acquired
    assert "acquire_hold" in an.trace
    assert g.id in an.analyze_frame(FRAME).newly_acquired


def test_fuzzy_name_needs_two_frames():
    p, g = pack_gift()
    typo = g.name[:-1] + ("가" if g.name[-1] != "가" else "나")
    an = make(typo, {p.pack_id}, p.pack_id)
    r1 = an.analyze_frame(FRAME)
    if r1.newly_acquired:  # 오타가 우연히 통째 일치하는 일은 없지만, 일치했다면 exact 로 확정된 것
        assert r1.acquire_evidence["kind"] == "exact"
        return
    assert g.id in an.analyze_frame(FRAME).newly_acquired


def test_two_letter_name_inside_longer_text_is_not_matched():
    for p in REPO.packs:
        for g in p.gifts:
            n = g.name.replace(" ", "")
            if len(n) == 2:
                got, kind = REPO.match_gift_from_ocr_detail("받은 " + n + "를 쓴다", general=False)
                assert got is None or got.id != g.id or kind != "exact"
                return


def test_evidence_image_has_rectangles_and_caption():
    p, g = pack_gift()
    ev = make(g.name, {p.pack_id}, p.pack_id).analyze_frame(FRAME).acquire_evidence
    ev = dict(ev, floor=3, pack=p.pack_name, packs_seen=p.pack_name, belongs=p.pack_name)
    with tempfile.TemporaryDirectory() as d:
        png = save_acquire_evidence(FRAME, ev, Path(d))
        with Image.open(png) as im:  # 윈도우에서는 열린 파일을 임시 폴더째 지울 수 없다
            assert im.width == FRAME.width and im.height > FRAME.height  # 아래에 근거 글 띠
        txt = png.with_suffix(".txt").read_text(encoding="utf-8")
        for mark in ("①", "②", "③", "④", g.name, p.pack_name):
            assert mark in txt
