"""인식 영역이 창 크기·비율에 맞게 잡히는지.

- 사장님 PC 캡처(1920x1294 = 1.484:1, 16:9가 아님)의 실제 프레임으로 가호·획득 팝업·시작 선택 화면을 읽는다.
- 16:9 이상의 창에서는 예전 계산과 똑같은 영역이 나온다 (지금까지 되던 인식이 그대로).
- 같은 화면을 다른 크기로 키우고 줄여도(실행 중 창 크기 변경), 검은 여백이 붙어도 같은 결과가 나온다.
- 창 크기를 조금씩 바꿀 때 영역이 튀지 않는다."""
from __future__ import annotations

import pathlib

import numpy as np
import pytest
from PIL import Image

from geodeonbar import blessings as BL
from geodeonbar import frame as FR
from geodeonbar import startscreen as SS
from geodeonbar.analyzer import ScreenAnalyzer
from geodeonbar.layout import compute_ocr_rois, pack_select_slots, pack_select_title
from geodeonbar.ocr import OcrUnavailable, create_ocr
from geodeonbar.repository import PackRepository

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
_NEEDS_FRAMES = ("BLESS", "POPUP", "OBSERVE", "STARTPICK")  # 실캡처 프레임은 저장소에 없다: 없으면 이 프레임을 쓰는 테스트만 건너뛴다


def _load_frame(name):
    path = FIX / name
    return Image.open(path).convert("RGB") if path.exists() else None


@pytest.fixture(autouse=True)
def _skip_without_frames(request):
    fn = getattr(request.node, "function", None)
    if fn is None:
        return
    names = set(fn.__code__.co_names)
    used = names & set(_NEEDS_FRAMES)
    if "_acq_retry_calls" in names:  # 이 도우미는 POPUP 프레임을 쓴다
        used.add("POPUP")
    if any(globals()[n] is None for n in used):
        pytest.skip("실캡처 프레임(tests/fixtures/r1484_*.webp)이 없어 건너뜀")
    callspec = getattr(request.node, "callspec", None)
    if callspec is not None and any(v is None for v in callspec.params.values()):
        pytest.skip("실캡처 프레임이 없어 건너뜀")


BLESS = _load_frame("r1484_bless.webp")
POPUP = _load_frame("r1484_popup.webp")
OBSERVE = _load_frame("r1484_observe.webp")
STARTPICK = _load_frame("r1484_startpick.webp")
SIZES = [(1920, 1294), (1280, 863), (960, 647), (2707, 1824), (1600, 1078)]  # 창 크기를 바꿔도 비율은 같은 화면


def _resize(img: Image.Image, size) -> Image.Image:
    return img if img.size == tuple(size) else img.resize(size, Image.LANCZOS)


def _bbox(arr: np.ndarray, mask: np.ndarray):
    ys, xs = np.nonzero(mask)
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1) if len(xs) else None


# ---------- 가호 (사장님 1.484:1 프레임) ----------
@pytest.mark.parametrize("size", SIZES)
def test_bless_levels_read_at_any_size(size):
    assert BL.read_levels(_resize(BLESS, size)) == [2] * 10


@pytest.mark.parametrize("size", SIZES)
def test_bless_title_rect_holds_whole_title(size):
    img = _resize(BLESS, size)
    a = np.asarray(img).astype(int)
    h, w = a.shape[:2]
    blue = (a[..., 2] > 200) & (a[..., 0] < 110) & (a[..., 1] < 150)  # 제목 글자의 파란색
    blue[int(h * 0.12):, :] = False
    blue[:, int(w * 0.4):] = False
    box = _bbox(a, blue)
    assert box is not None
    l, t, r, b = BL.title_rect(w, h)
    assert l <= box[0] and t <= box[1] and r >= box[2] and b >= box[3], (size, box, (l, t, r, b))


class _BlessOcr(ScreenAnalyzer):
    """제목 칸만 '시지프 별의 가호'로 읽히는 분석기 (글자 읽기 없이 위치·여백 처리만 본다)."""

    def __init__(self):
        super().__init__(PackRepository(ROOT / "LimbusOverlay"), ocr=None)
        self.title_boxes = []

    def _recognize(self, frame, rect, name, boost=False):
        if name == "bless_title":
            self.title_boxes.append((frame.size, tuple(rect)))
            return "시지프 별의 가호"
        return ""


def _pad(img: Image.Image, l=0, t=0, r=0, b=0) -> Image.Image:
    out = Image.new("RGB", (img.width + l + r, img.height + t + b), (0, 0, 0))
    out.paste(img, (l, t))
    return out


@pytest.mark.parametrize("pads", [(0, 0, 0, 0), (180, 0, 180, 0), (0, 90, 0, 90), (120, 70, 90, 80), (700, 0, 700, 0)])
def test_black_bars_do_not_matter(pads):
    img = _pad(BLESS, *pads)
    res = _BlessOcr().analyze_frame(img)
    assert res.blessings == [2] * 10, pads


def test_bars_found_exactly_and_dark_screens_left_alone():
    pads = (100, 60, 70, 90)
    got = FR.bars(_pad(BLESS, *pads))  # 프레임 자체의 어두운 가장자리가 붙어서 조금 더 크게 나올 수 있다
    assert all(p - 8 <= g <= p + 45 for g, p in zip(got, pads)), got
    assert max(FR.bars(BLESS)) < 40  # 여백이 없는 화면은 거의 그대로
    dark = np.zeros((777, 1337, 3), dtype=np.uint8)
    dark[100:140, 40:260] = 70  # 거의 새까만 화면(암전·로딩)은 여백이 아니라 그냥 어두운 화면
    assert FR.bars(Image.fromarray(dark)) == (0, 0, 0, 0)


# ---------- 획득 팝업 ----------
def _badge_box(img: Image.Image):
    a = np.asarray(img).astype(int)
    h, w = a.shape[:2]
    red = (a[..., 0] > 200) & (a[..., 1] < 50) & (a[..., 2] < 50)
    red[: int(h * 0.45), :] = False
    red[int(h * 0.75):, :] = False
    red[:, int(w * 0.5):] = False
    return _bbox(a, red)


@pytest.mark.parametrize("size", SIZES)
def test_popup_name_and_icon_rois_hold_the_popup_parts(size):
    img = _resize(POPUP, size)
    w, h = img.size
    rois = compute_ocr_rois(w, h)
    bb = _badge_box(img)  # 빨간 이름 배지
    assert bb is not None
    n = rois.acquire_name
    assert n.left <= bb[0] and n.top <= bb[1] and n.right >= bb[2] and n.bottom >= bb[3], (size, bb, tuple(n))
    k = w / POPUP.width  # 아이콘 그림 자리 (1920 기준 510~720 x 450~660)
    ic = rois.acquire_icon
    want = (510 * k, 450 * k, 720 * k, 660 * k)
    inter = max(0, min(ic.right, want[2]) - max(ic.left, want[0])) * max(0, min(ic.bottom, want[3]) - max(ic.top, want[1]))
    assert inter >= 0.85 * (want[2] - want[0]) * (want[3] - want[1]), (size, tuple(ic), want)
    assert ic.width * ic.height <= 1.6 * (want[2] - want[0]) * (want[3] - want[1])
    head = rois.acquire_header  # 제목 띠(1920 기준 y 350~410)가 들어 있다
    assert head.top <= 350 * k and head.bottom >= 410 * k and head.left <= 700 * k and head.right >= 1230 * k


# ---------- 시작 선택 화면 (아이콘 그림으로 3칸 읽기) ----------
@pytest.mark.parametrize("size", [(1920, 1294), (1280, 863)])
def test_startpick_panel_reads_three_gifts(size):
    class A(ScreenAnalyzer):
        def _recognize(self, frame, rect, name, boost=False):
            return "선택한 E.G.O 기프트" if name == "gp_start_header" else ""

    repo = PackRepository(ROOT / "LimbusOverlay")
    res = A(repo, None).analyze_frame(_resize(STARTPICK, size))
    assert res.gift_source == "startpick"
    assert res.route_gifts == {"gift_00002353", "gift_0000235c", "gift_000023ae"}  # 사원증, 휴대용 전지 소켓, 순찰용 손전등 (일반 기프트)


@pytest.mark.parametrize("size", [(1920, 1294), (1280, 863)])
def test_observe_panel_reads_icons(size):
    class A(ScreenAnalyzer):
        def _recognize(self, frame, rect, name, boost=False):
            return {"gp_obs_header": "선택한 E.G.O 기프트", "obs_title": "E.G.O 기프트 관측"}.get(name, "")

    res = A(PackRepository(ROOT / "LimbusOverlay"), None).analyze_frame(_resize(OBSERVE, size))
    assert res.gift_source == "observe"
    assert {"gift_8bed4239", "gift_a7e745a5"} <= set(res.observed)  # 깨진 안경, 다한 쓸모 맺힌 증오


# ---------- 16:9 이상은 예전과 똑같다 ----------
def test_16x9_and_wider_match_old_rois():
    r = compute_ocr_rois(1920, 1080)
    assert max(abs(a - b) for a, b in zip(tuple(r.acquire_header), (480, 151, 1440, 335))) <= 2
    assert max(abs(a - b) for a, b in zip(tuple(r.map_floor_pack), (0, 22, 702, 497))) <= 2
    # 시작·끝·승리 화면 영역은 16:9 이상에서 옛 값과 한 픽셀도 다르지 않다 (옛 값을 직접 적어 둔 것)
    assert tuple(SS.start_roi(1920, 1080)) == (1574, 745, 1888, 940)
    assert tuple(SS.end_roi(1920, 1080)) == (53, 65, 571, 292)
    assert tuple(SS.victory_roi(1920, 1080)) == (38, 346, 307, 540)
    assert tuple(SS.start_roi(3440, 1440)) == (2979, 994, 3397, 1253)  # 21:9도 그대로
    assert tuple(SS.end_roi(1280, 720)) == (35, 43, 381, 194)


# ---------- 모든 비율에서 영역이 화면 안, 크기를 바꿀 때 연속 ----------
RATIOS = [(1920, 1080), (1920, 1200), (1920, 1294), (2560, 1080), (3440, 1440), (1280, 720), (800, 600), (1000, 1000)]


def _all_rects(w, h):
    out = [(n, tuple(rc)) for n, rc in compute_ocr_rois(w, h).named() if rc is not None]
    t = pack_select_title(w, h)
    out.append(("pack_title", tuple(t)))
    for i, (card, name) in enumerate(pack_select_slots(w, h, 5)):
        out += [(f"card{i}", tuple(card)), (f"cardname{i}", tuple(name))]
    out += [("start", tuple(SS.start_roi(w, h))), ("end", tuple(SS.end_roi(w, h))), ("victory", tuple(SS.victory_roi(w, h))),
            ("bless_title", BL.title_rect(w, h))]
    return out


@pytest.mark.parametrize("w,h", RATIOS)
def test_every_roi_inside_frame(w, h):
    for name, (l, t, r, b) in _all_rects(w, h):
        assert 0 <= l < r <= w and 0 <= t < b <= h, (w, h, name, (l, t, r, b))


def test_rois_do_not_jump_while_resizing():
    """높이 1080에서 폭을 1300~3000으로 조금씩 늘릴 때(창 가장자리를 끄는 것) 영역 가장자리가 갑자기 튀지 않는다."""
    prev = None
    for w in range(1300, 3001, 25):
        cur = {n: rc for n, rc in _all_rects(w, 1080)}
        if prev is not None:
            for n, rc in cur.items():
                if n.startswith("theme_slot") or n.startswith("obs_slot") or n in ("progress_head", "progress_pack", "obs_header", "start"):
                    continue  # 오른쪽 끝에 붙은 요소는 창 폭이 바뀌면 같이 움직이는 게 맞다
                moved = max(abs(a - b) for a, b in zip(rc, prev[n]))
                assert moved <= 40, (w, n, moved)
        prev = cur

# ---------- 작은 창의 Windows OCR / 원본 프레임 근거 좌표 ----------
@pytest.fixture(scope="module")
def windows_ocr():
    try:
        return create_ocr()
    except OcrUnavailable as exc:
        pytest.skip(str(exc))


@pytest.mark.parametrize("frame_size", [(1280, 863), (960, 647)])
def test_small_window_recognition_with_windows_ocr(windows_ocr, frame_size):
    analyzer = ScreenAnalyzer(PackRepository(ROOT / "LimbusOverlay"), windows_ocr)
    for img, source, expected in [
        (POPUP, "acquire", {"gift_00002353"}),
        (OBSERVE, "observe", {"gift_8bed4239", "gift_a7e745a5"}),
        (STARTPICK, "startpick", {"gift_00002353", "gift_0000235c", "gift_000023ae"}),
    ]:
        for size in (img.size, frame_size, img.size):
            result = analyzer.analyze_frame(_resize(img, size))
            assert result.gift_source == source, (size, analyzer.trace)
            assert expected <= result.observed | result.route_gifts, (size, analyzer.trace)
    assert analyzer.analyze_frame(_resize(BLESS, frame_size)).blessings == [2] * 10
    assert not analyzer.popup_seen


def test_acquire_evidence_boxes_land_on_original_frame_with_bars(windows_ocr):
    from geodeonbar.diagnose import draw_acquire_evidence, draw_rois

    pads = (96, 58, 120, 70)
    img = _pad(_resize(POPUP, (1280, 863)), *pads)
    analyzer = ScreenAnalyzer(PackRepository(ROOT / "LimbusOverlay"), windows_ocr)
    result = analyzer.analyze_frame(img)
    ev = result.acquire_evidence
    assert ev is not None and ev["gift_id"] == "gift_00002353", analyzer.trace
    inner, (ox, oy) = FR.trim_bars(img)
    rois = compute_ocr_rois(*inner.size)
    for key in ("header", "name", "icon"):
        expected = getattr(rois, "acquire_" + key).translated(ox, oy)
        assert tuple(expected) == ev["rects"][key]
    name = rois.acquire_name.translated(ox, oy)
    assert draw_acquire_evidence(img, ev).getpixel((name.left, name.top)) == (255, 60, 60)
    diag = draw_rois(img)
    assert diag.size == img.size
    assert diag.getpixel((name.left, name.top)) == (0, 160, 255)


def test_header_misread_requires_popup_plaque():
    from geodeonbar.analyzer import is_acquire_header

    misread = "E.G.O 기프트를 획특했습니다."
    assert not is_acquire_header(misread)
    assert is_acquire_header(misread, _resize(POPUP, (1280, 863)))
    for img in (BLESS, OBSERVE, STARTPICK):
        assert not is_acquire_header(misread, _resize(img, (1280, 863)))
    assert is_acquire_header("E.G.O 기프트를 획득했습니다.")
    assert not is_acquire_header("획득 E.G.O 기프트")  # 선택 화면 카드 딱지는 그대로 제외
    assert not is_acquire_header("E.G.O 기프트 관측")


@pytest.mark.parametrize("size", [(1482, 999), (1484, 1000), (1485, 1001)])
def test_small_header_retry_does_not_flip_at_height_1000(size):
    """프레임 높이 999/1000/1001 경계에서 대비 재시도가 갑자기 켜지고 꺼지지 않는다 (머리글 칸 높이로 가른다)."""
    calls = []

    class A(ScreenAnalyzer):
        def _recognize(self, frame, rect, name, boost=False):
            calls.append((name, boost))
            if name.startswith(("gp_obs_header", "gp_start_header")) and boost:  # 대비를 키워야만 읽히는 흐린 머리글
                return "선택한 E.G.O 기프트"
            return "E.G.O 기프트 관측" if name == "obs_title" else ""

    repo = PackRepository(ROOT / "LimbusOverlay")
    res = A(repo, None).analyze_frame(_resize(OBSERVE, size))
    assert res.gift_source == "observe", size
    assert ("gp_obs_header_boost", True) in calls


def test_big_header_skips_the_retry():
    from geodeonbar.giftscreens import OBS

    for size in [(1482, 999), (1484, 1000), (1485, 1001)]:
        assert OBS.rects(*size)[0].height < 45, size  # 세 크기 모두 같은 쪽(재시도)
    assert OBS.rects(2560, 1440)[0].height >= 45  # 큰 창은 재시도 없이 한 번에 읽는다


# ---------- 획득 머리글 재시도 경계 (170px) ----------
def _acq_retry_calls(size):
    """'획득 E.G.O 기프트'(선택 화면 카드 딱지 모양)로 잘못 읽힌 머리글일 때 확대 재시도가 불렸는지."""
    calls = []

    class A(ScreenAnalyzer):
        def _recognize(self, frame, rect, name, boost=False):
            return "획득 E.G.O 기프트" if name == "acquire_header" else ""

        def _recognize_enlarged(self, frame, rect, name, *a, **k):
            calls.append(name)
            return ""

    repo = PackRepository(ROOT / "LimbusOverlay")
    A(repo, None).analyze_frame(_resize(POPUP, size))
    return calls


@pytest.mark.parametrize("size,expect_height", [((1690, 1139), 169), ((1692, 1140), 170)])
def test_acquire_header_retry_boundary_at_170px(size, expect_height):
    h = compute_ocr_rois(*size).acquire_header.height
    assert h == expect_height
    calls = _acq_retry_calls(size)
    assert ("acquire_header_enlarged" in calls) == (h < 170), (size, h, calls)


def test_acquire_header_retry_skipped_on_big_window_2560x1440():
    assert compute_ocr_rois(2560, 1440).acquire_header.height >= 170
    assert _acq_retry_calls((2560, 1440)) == []  # 큰 창은 재시도 없이 한 번에 읽는다
