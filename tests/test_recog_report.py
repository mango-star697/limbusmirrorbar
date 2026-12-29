"""인식 성적표의 정답 화면: 그림 겹쳐 보기가 모두 기준을 넘는다 (글자 인식이 필요 없는 부분)."""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import recog_report as RR  # noqa: E402
from geodeonbar import popupart  # noqa: E402
from geodeonbar.repository import PackRepository  # noqa: E402

REPO = PackRepository(ROOT / "LimbusOverlay")


def test_every_labeled_popup_passes_art_threshold():
    cases = RR.load_cases()
    assert len(cases) >= 6
    for c in cases:
        frame = Image.open(RR.FIX / c["file"]).convert("RGB")
        gift = RR.gift_by_name(REPO, c["acquire"])
        assert gift is not None, c
        sc = popupart.score(frame, popupart.art_rect(*frame.size), REPO.load_gift_icon(gift))
        assert sc >= popupart.ART_MIN, (c["file"], sc)
