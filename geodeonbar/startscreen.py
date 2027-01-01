"""거울 던전의 시작·끝 화면 감지.

- 시작: 입장 직전 '편성 확인' 화면 오른쪽 아래의 '별빛 보너스 ★ 120 / 확인' 상자에서 별 모양을 찾는다.
  그 화면이 사라지는 순간(= 확인을 눌러 들어감)을 시작으로 본다.
- 끝: '탐사 완료' 결과 화면 왼쪽 위의 '탐사 완료' 제목 글자를 찾는다. 그 화면이 나타나는 순간을 끝으로 본다.
두 화면 모두 그림 비교(정규화 상관)로 판별해서, 글자 인식(OCR) 없이도 가볍고 안정적이다.
"""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple

import numpy as np
from PIL import Image

from .frame import fit, trim_bars
from .layout import Rect
from .stopwatch_assets import asset_path

SCALES = (0.86, 0.93, 1.0, 1.07, 1.15)
HALF = 2  # 속도를 위해 절반 크기로 줄여서 비교


def start_roi(width: int, height: int) -> Rect:
    """오른쪽 아래 '별빛 보너스 / 확인' 상자 영역 (게임 화면 오른쪽 끝, 높이 기준 비율).
    세로는 가운데 정렬이다: 1717x1322(1.3:1) 실제 영상에서 이 상자는 아래쪽 끝이 아니라 16:9 틀을 가운데에 둔 위치(높이의 66~76%)에 있었다.
    (아래쪽 끝 기준으로 잡으면 창이 좁을 때 영역이 상자보다 한참 아래로 어긋나 감지가 안 됐다.)"""
    h, oy, _e = fit(width, height)
    left = max(0, int(round(width - h * 0.32)))
    right = max(left + 1, int(round(width - h * 0.03)))
    top = int(round(oy + h * 0.69))
    bottom = max(top + 1, int(round(oy + h * 0.87)))
    return Rect(left, top, min(right, width), min(bottom, height))


def end_roi(width: int, height: int) -> Rect:
    """'탐사 완료' 결과 화면 왼쪽 위 제목 영역 (화면 가운데 기준, 높이 비율)."""
    h, _c, _e = fit(width, height)  # 왼쪽 위에 붙어 있다 (위쪽 기준)
    cx = width / 2.0
    left = max(0, int(round(cx - h * 0.84)))
    right = max(left + 1, int(round(cx - h * 0.36)))
    top = int(round(h * 0.06))
    bottom = max(top + 1, int(round(h * 0.27)))
    return Rect(left, top, min(right, width), min(bottom, height))


def victory_roi(width: int, height: int) -> Rect:
    """'전투 승리' 결과 화면 왼쪽의 막대그래프 아이콘 영역 (가로는 화면 너비, 세로는 화면 높이 비율)."""
    w = float(width)
    h, oy, _e = fit(width, height)
    left = int(round(w * 0.02))
    right = max(left + 1, int(round(w * 0.16)))
    top = int(round(oy + h * 0.32))
    bottom = max(top + 1, int(round(oy + h * 0.50)))
    return Rect(left, top, min(right, width), min(bottom, height))


def _ncc_max(area: np.ndarray, tmpl: np.ndarray) -> float:
    """area 위에서 tmpl 을 밀어 가며 얻는 정규화 상관의 최댓값 (-1~1)."""
    th, tw = tmpl.shape
    ah, aw = area.shape
    if th > ah or tw > aw or th < 4 or tw < 4:
        return -1.0
    t = tmpl - tmpl.mean()
    tn = float(np.sqrt((t * t).sum()))
    if tn < 1e-6:
        return -1.0
    win = np.lib.stride_tricks.sliding_window_view(area, (th, tw)).reshape(-1, th * tw)
    wm = win - win.mean(axis=1, keepdims=True)
    num = wm @ t.reshape(-1)
    den = np.sqrt((wm * wm).sum(axis=1)) * tn
    ok = den > 1e-6
    if not ok.any():
        return -1.0
    return float((num[ok] / den[ok]).max())


class ScreenDetector:
    """영역(roi) 안에서 템플릿 그림을 찾아 '그 화면이다/아니다'를 판단한다."""

    def __init__(self, asset: str, roi_fn: Callable[[int, int], Rect], ref_h: float, threshold: float,
                 template: Optional[Image.Image] = None, scales=SCALES, half: int = HALF):
        if template is None:
            try:
                template = Image.open(asset_path(asset)).convert("L")
            except (OSError, ValueError):
                template = None
        self.template, self.roi_fn, self.ref_h, self.threshold = template, roi_fn, ref_h, threshold
        self.scales, self.half = scales, half
        self.last_score = 0.0

    @property
    def available(self) -> bool:
        return self.template is not None

    def score(self, img: Image.Image) -> float:
        if self.template is None:
            return 0.0
        img, _ = trim_bars(img)  # 검은 여백이 있으면 게임 화면만 본다
        w, h = img.size
        r = self.roi_fn(w, h)
        crop = img.crop((r.left, r.top, r.right, r.bottom)).convert("L")
        crop = crop.resize((max(1, crop.width // self.half), max(1, crop.height // self.half)), Image.BILINEAR)
        area = np.asarray(crop, np.float32)
        best = -1.0
        for s in self.scales:
            k = (fit(w, h)[0] / self.ref_h) * s / self.half
            tw = max(4, round(self.template.width * k))
            th = max(4, round(self.template.height * k))
            t = np.asarray(self.template.resize((tw, th), Image.BILINEAR), np.float32)
            best = max(best, _ncc_max(area, t))
        return best

    def detect(self, img: Image.Image) -> bool:
        self.last_score = self.score(img)
        return self.last_score >= self.threshold


# 별 배지가 많은 카드 화면 같은 오탐은 0.75 이하, 로딩 화면(전투 팁)은 0.86 정도까지 나왔고, 실제 화면은 0.96 이상 -> 기준 0.93
class StartScreenDetector(ScreenDetector):
    def __init__(self, template: Optional[Image.Image] = None):
        super().__init__("start_star.webp", start_roi, 995.0, 0.93, template)


class EndScreenDetector(ScreenDetector):
    def __init__(self, template: Optional[Image.Image] = None):
        super().__init__("end_title.webp", end_roi, 667.0, 0.80, template)


class VictoryScreenDetector(ScreenDetector):
    """'전투 승리' 결과 화면 왼쪽의 막대그래프 아이콘. 던전 마지막 전투를 이기면 '탐사 완료' 화면보다 먼저 나온다.
    일반 전투 뒤에도 나올 수 있어서 이것만으로 끝을 정하지 않고, 뒤따라 '탐사 완료'가 나왔을 때 끝 시각을 앞당기는 데만 쓴다."""

    def __init__(self, template: Optional[Image.Image] = None):
        super().__init__("victory_icon.webp", victory_roi, 1836.0, 0.80, template,
                         scales=(0.7, 0.8, 0.9, 1.0, 1.12, 1.25), half=3)


class StartWatcher:
    """'시작 화면이 보임' 신호를 시간순으로 받아, 사라지는 순간에 시작 이벤트를 낸다.

    - 보이다가 사라진 게 연속 ABSENT_NEEDED 번 확인되면 시작 (한 번 놓친 것은 무시)
    - 사라진 시각은 '마지막으로 보인 때'와 '처음 안 보인 때'의 가운데로 잡는다
    - 시작 직후 CANCEL_WINDOW 초 안에 그 화면이 다시 나타나면 취소 (뒤로 가기 눌렀다가 돌아온 경우)
    """

    ABSENT_NEEDED = 2
    CANCEL_WINDOW = 45.0

    def __init__(self, clock: Callable[[], float]):
        self.clock = clock
        self.seen = False
        self.last_seen_t = 0.0
        self.first_absent_t: Optional[float] = None
        self.absent_n = 0
        self.started_t: Optional[float] = None

    def reset(self) -> None:
        self.__init__(self.clock)

    def feed(self, present: bool) -> List[Tuple[str, float]]:
        """present 를 한 번 넣고, 일어난 이벤트 [(종류, 몇 초 전), ...] 를 돌려준다. 종류: 'start' | 'cancel'."""
        now = self.clock()
        out: List[Tuple[str, float]] = []
        if present:
            if self.started_t is not None and now - self.started_t <= self.CANCEL_WINDOW:
                out.append(("cancel", 0.0))
            self.started_t = None
            self.seen = True
            self.last_seen_t = now
            self.first_absent_t = None
            self.absent_n = 0
            return out
        if not self.seen:
            return out
        if self.first_absent_t is None:
            self.first_absent_t = now
        self.absent_n += 1
        if self.absent_n >= self.ABSENT_NEEDED:
            gone = (self.last_seen_t + self.first_absent_t) / 2.0
            self.started_t = gone
            self.seen = False
            self.first_absent_t = None
            self.absent_n = 0
            out.append(("start", max(0.0, now - gone)))
        return out


class EndWatcher:
    """'탐사 완료' 화면이 보이는 신호를 받아, 나타나는 순간 끝 이벤트를 낸다.

    - 연속 PRESENT_NEEDED 번 보여야 끝으로 본다 (한 번 스친 오인식 무시)
    - 나타난 시각은 '직전에 안 보인 때'와 '처음 보인 때'의 가운데로 잡는다
    - 한 번 끝을 냈으면, 그 화면이 사라졌다가 다시 나타날 때까지 다시 내지 않는다
    """

    PRESENT_NEEDED = 2

    def __init__(self, clock: Callable[[], float]):
        self.clock = clock
        self.last_absent_t: Optional[float] = None
        self.first_present_t: Optional[float] = None
        self.present_n = 0
        self.fired = False

    def reset(self) -> None:
        self.__init__(self.clock)

    def feed(self, present: bool) -> List[Tuple[str, float]]:
        now = self.clock()
        if not present:
            self.last_absent_t = now
            self.first_present_t = None
            self.present_n = 0
            self.fired = False
            return []
        if self.fired:
            return []
        if self.first_present_t is None:
            self.first_present_t = now
        self.present_n += 1
        if self.present_n >= self.PRESENT_NEEDED:
            self.fired = True
            base = self.last_absent_t if self.last_absent_t is not None else self.first_present_t
            appeared = (base + self.first_present_t) / 2.0
            return [("end", max(0.0, now - appeared))]
        return []


class VictoryMemory:
    """'전투 승리' 화면이 언제 나타났는지 기억해 둔다. 탐사 완료 화면이 나오면 그 직전 승리 화면 시각을 꺼내 쓴다.

    - 연속 PRESENT_NEEDED 번 보여야 '나타남'으로 본다
    - 나타난 시각은 '직전에 안 보인 때'와 '처음 보인 때'의 가운데
    - 마지막으로 보인 지 WINDOW 초가 지난 기록은 버린다 (한참 전 일반 전투의 승리 화면)
    """

    PRESENT_NEEDED = 2
    WINDOW = 180.0

    def __init__(self, clock: Callable[[], float]):
        self.clock = clock
        self.reset()

    def reset(self) -> None:
        self.last_absent_t: Optional[float] = None
        self.first_present_t: Optional[float] = None
        self.present_n = 0
        self.appeared_t: Optional[float] = None  # 확정된 '나타난 시각'
        self.last_seen_t: Optional[float] = None

    def feed(self, present: bool) -> None:
        now = self.clock()
        if not present:
            self.last_absent_t = now
            self.first_present_t = None
            self.present_n = 0
            return
        if self.first_present_t is None:
            self.first_present_t = now
        self.present_n += 1
        if self.present_n >= self.PRESENT_NEEDED:
            if self.appeared_t is None or self.present_n == self.PRESENT_NEEDED:
                base = self.last_absent_t if self.last_absent_t is not None else self.first_present_t
                self.appeared_t = (base + self.first_present_t) / 2.0
            self.last_seen_t = now

    def ago(self) -> Optional[float]:
        """가장 최근 승리 화면이 나타난 게 몇 초 전인지. 없거나 너무 오래됐으면 None."""
        if self.appeared_t is None or self.last_seen_t is None:
            return None
        now = self.clock()
        if now - self.last_seen_t > self.WINDOW:
            return None
        return max(0.0, now - self.appeared_t)
