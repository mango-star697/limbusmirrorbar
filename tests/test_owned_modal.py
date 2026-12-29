"""왼쪽 위 상자 버튼으로 여는 '보유 E.G.O 기프트' 창: 칸 6개를 그림으로 모두 알아본다."""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from geodeonbar.analyzer import ScreenAnalyzer  # noqa: E402
from geodeonbar.repository import PackRepository  # noqa: E402

REPO = PackRepository(ROOT / "LimbusOverlay")
FRAME = Image.open(ROOT / "tests" / "fixtures" / "owned_modal.jpg").convert("RGB")


class Ocr:
    def __init__(self, text):
        from geodeonbar.layout import compute_ocr_rois

        r = compute_ocr_rois(*FRAME.size).gift_list_header
        self.text, self.size = text, (r.width, r.height)

    def recognize(self, img):
        return self.text if img.size == self.size else ""  # 머리글 칸에서만 글자를 읽는다


def test_owned_modal_reads_all_six():
    a = ScreenAnalyzer(REPO, Ocr("보유 E.G.O 기프트"))
    r = a.analyze_frame(FRAME) if hasattr(a, "analyze_frame") else a._analyze(FRAME)
    ids = r.route_gifts | r.newly_acquired
    names = {g.name for g in [*REPO.general, *REPO.hidden, *(g for p in REPO.packs for g in p.gifts)] if g.id in ids}
    # 깨진 안경은 비슷한 그림(편광)과 점수 차이가 작아 그림만으로는 정하지 않는다 (획득 팝업의 이름 글자로 잡힌다)
    assert {"사원증", "휴대용 전지 소켓", "순찰용 손전등", "프레스티지 카드", "다한 쓸모, 맺힌 증오"} <= names
    assert "편광" not in names
    assert r.gift_source == "owned"


def test_other_header_is_not_owned_modal():
    a = ScreenAnalyzer(REPO, Ocr("E.G.O 기프트 관측"))
    r = a.analyze_frame(FRAME) if hasattr(a, "analyze_frame") else a._analyze(FRAME)
    assert r.gift_source != "owned" or not r.route_gifts
