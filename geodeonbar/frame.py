"""게임 화면이 캡처 그림 안에서 실제로 그려지는 위치를 계산한다. 인식 영역(ROI)은 모두 여기를 거쳐 잡는다.

영역 값은 어떤 화면 크기(기준 화면 `ref`)에서 잰 것이다. 지금 그림 크기로 옮길 때는 다음 규칙을 쓴다.
- 지금 창이 기준 화면보다 넓거나 같은 비율이면(예: 기준 1.70인데 16:9 1.78, 21:9 2.33) 높이에 비례해 옮긴다 = 예전 계산(높이 기준)과 똑같다
  -> 지금까지 되던 인식은 그대로다.
- 기준 화면보다 좁으면(16:10 1.6, 1.484:1 …) 폭에 비례해 옮기고 남는 높이는 요소가 붙은 자리에 따라 나눈다.
  예전처럼 높이 기준으로 잡으면 이 구간에서 영역이 어긋났다 (1.484:1에서 가호 제목이 잘리고 획득 팝업 아이콘이 틀어진 원인).
  실측: 같은 팝업이 폭의 57.5%(1338x775, 1.73) / 57.8%(1920x1294, 1.484)로, 게임 UI는 폭에 비례한다.
- 요소가 붙은 자리(앵커): 'S' 왼쪽/위쪽 끝, 'C' 가운데, 'E' 오른쪽/아래쪽 끝. 제목·뒤로 가기는 창이 세로로 길어져도 위쪽에 붙어 있고, 팝업·카드는 가운데에 있다.
프레임마다 실제 그림 크기로 새로 계산하므로 실행 중 창 크기를 바꿔도 그대로 맞는다.

검은 여백(레터박스)이 그림에 들어 있으면 `trim_bars`로 먼저 걷어 낸 뒤 계산한다."""
from __future__ import annotations

from typing import Tuple

import numpy as np
from PIL import Image


def scale(width: int, height: int, ref: Tuple[float, float]) -> float:
    """`ref` 크기 그림에 비해 지금 그림의 게임 화면이 몇 배인가 (위 규칙)."""
    w0, h0 = float(ref[0]), float(ref[1])
    return height / h0 if width * h0 >= height * w0 else width / w0


def _axis(v: float, size: int, ref_size: float, k: float, anchor: str) -> float:
    """한 축의 좌표를 옮긴다. anchor: 'S'(왼/위 끝 기준), 'C'(가운데 기준), 'E'(오른/아래 끝 기준)."""
    if anchor == "S":
        return v * k
    if anchor == "E":
        return size - (ref_size - v) * k
    return size / 2.0 + (v - ref_size / 2.0) * k


def to_px(box, width: int, height: int, ref: Tuple[float, float] = (1467.0, 802.0), ax: str = "C", ay: str = "C", exact: bool = False):
    """`ref` 크기 그림에서 잰 상자(왼,위,오른,아래)를 지금 그림 크기에 옮긴다.
    크기는 위 `scale` 규칙으로 정해지고, 위치는 UI 요소가 붙어 있는 자리(앵커)를 기준으로 옮긴다:
    ax 'S'=왼쪽 끝 'C'=가운데 'E'=오른쪽 끝, ay 'S'=위쪽 끝 'C'=가운데 'E'=아래쪽 끝.
    (제목·뒤로 가기 같은 왼쪽 위 요소는 창이 세로로 길어져도 위쪽에 붙어 있고, 팝업·카드는 가운데에 있다.)"""
    l, t, rt, b = box
    k = scale(width, height, ref)
    x1, x2 = (_axis(v, width, ref[0], k, ax) for v in (l, rt))
    y1, y2 = (_axis(v, height, ref[1], k, ay) for v in (t, b))
    if exact:  # 그림 밖으로 나가도 자르지 않은 실수 값 (그림 점수 계산용)
        return (x1, y1, x2, y2)
    return (max(0, int(round(x1))), max(0, int(round(y1))), min(width, int(round(x2))), min(height, int(round(y2))))


def fit(width: int, height: int, a0: float = 1.69) -> Tuple[float, float, float]:
    """높이 비율로 잰 값을 쓰는 곳용: (틀 높이, 가운데 정렬 y 보정, 아래쪽 정렬 y 보정).
    창이 a0:1 이상이면 (높이, 0, 0) = 예전과 똑같고, 더 좁으면 폭에 맞춘 틀(높이 = 폭/a0)이 되어 남는 높이를 가운데·아래로 나눈다.
    위쪽에 붙은 요소는 보정 0을 쓴다."""
    h = float(height)
    he = min(h, width / a0)
    return he, (h - he) / 2.0, h - he


# ---- 검은 여백 ----
_BAR_MEAN = 4.0   # 이 줄/칸의 평균 밝기가 이보다 어두우면 여백 후보
_BAR_MAX = 14     # 가장 밝은 점도 이보다 어두워야 한다 (어두운 화면의 UI 가장자리와 구분)
_BAR_MIN = 0.03   # 전체 크기의 3% 이상이어야 여백으로 본다 (그보다 얇으면 무시. 게임 화면 자체의 어두운 가장자리 구분)
_BAR_CAP = 0.25   # 한쪽에서 최대 이만큼까지만 여백으로 본다 (16:9 안의 21:9 / 4:3 도 이보다 훨씬 작다)


def _run(flags: np.ndarray) -> int:
    n = 0
    for f in flags:
        if not f:
            break
        n += 1
    return n


def bars(img: Image.Image) -> Tuple[int, int, int, int]:
    """그림 가장자리의 순수한 검은 여백 (왼, 위, 오른, 아래) 픽셀 수. 없으면 모두 0."""
    w, h = img.size
    if w < 64 or h < 64:
        return (0, 0, 0, 0)
    step = max(1, min(w, h) // 270)
    g = np.asarray(img.convert("L"))[::step, ::step].astype(np.float32)
    gh, gw = g.shape
    col_dark = (g.mean(axis=0) < _BAR_MEAN) & (g.max(axis=0) <= _BAR_MAX)
    row_dark = (g.mean(axis=1) < _BAR_MEAN) & (g.max(axis=1) <= _BAR_MAX)

    def cut(flags: np.ndarray, total: int, n: int) -> Tuple[int, int]:
        a, b = _run(flags), _run(flags[::-1])
        cap = int(n * _BAR_CAP)
        a, b = min(a, cap), min(b, cap)
        ma = max(1, int(np.ceil(n * _BAR_MIN)))  # n칸 중 최소 칸 수
        return (a if a >= ma else 0, b if b >= ma else 0)

    l, r = cut(col_dark, w, gw)
    t, b = cut(row_dark, h, gh)
    # 진짜 여백은 양쪽이 비슷하게 생긴다(가운데 정렬). 한쪽에만 있는 어두운 띠는 어두운 화면 자체의 가장자리다:
    # 1712x1320 시작 선택 화면은 아래 44px 만 새까맸고, 이걸 여백으로 걷어 내면 영역이 통째로 어긋나 화면을 못 알아봤다.
    if not (l and r and abs(l - r) <= max(2, 0.35 * max(l, r))):
        l = r = 0
    if not (t and b and abs(t - b) <= max(2, 0.35 * max(t, b))):
        t = b = 0
    if not (l or t or r or b):
        return (0, 0, 0, 0)
    inner = g[t:gh - b, l:gw - r]
    if inner.size == 0 or float((inner > 10).mean()) < 0.10:
        return (0, 0, 0, 0)  # 남는 부분도 거의 새까만 화면(암전·로딩)이면 여백이 아니라 그냥 어두운 화면이다 (밝은 점이 10% 미만)
    k_x, k_y = w / gw, h / gh
    return (int(l * k_x), int(t * k_y), int(r * k_x), int(b * k_y))


def trim_bars(img: Image.Image) -> Tuple[Image.Image, Tuple[int, int]]:
    """검은 여백을 잘라 낸 그림과 잘라 낸 왼쪽·위쪽 크기를 돌려준다. 여백이 없으면 그림 그대로."""
    l, t, r, b = bars(img)
    if not (l or t or r or b):
        return img, (0, 0)
    w, h = img.size
    if w - l - r < w * 0.4 or h - t - b < h * 0.4:
        return img, (0, 0)
    return img.crop((l, t, w - r, h - b)), (l, t)
