"""획득 팝업의 그림이 어느 기프트 아이콘 파일과 같은 그림인지 겹쳐 보는 점수 (모바일 IconMatcher.popupArtScore 이식).

팝업에서 아이콘 그림이 그려지는 정사각형에 아이콘 파일을 그대로 겹쳐, 아이콘이 불투명한 곳의 색만 견준다.
테두리·등급 막대·속성 마크·배경이 끼지 않아 8x8 특징 비교보다 훨씬 잘 갈린다.
어느 기프트인지 고르는 데가 아니라 이름으로 고른 하나가 맞는지 보는 데만 쓴다."""
from __future__ import annotations

from typing import Optional

import numpy as np
from PIL import Image

from .frame import to_px

ART_SIZE = 48  # 아이콘을 줄이는 크기
ART_JITTER = 2  # 상하좌우로 흔들어 보는 폭 (줄인 픽셀)
ART_MIN = 0.80  # 이만큼 같아야 이름으로 고른 기프트가 맞다고 본다 (실측: 맞는 기프트 0.89~0.94, 다른 기프트 최고 0.63)

# 팝업에서 아이콘 그림이 그려지는 정사각형: 가운데 x = cx - ref_w * ART_CX, 가운데 y = h * ART_CY, 한 변 = h * ART_SIDE
ART_CX, ART_CY, ART_SIDE = 0.176, 0.408, 0.15


_REF = (1490.0, 846.0)  # 위 값을 잰 화면 크기 (실제 팝업 캡처)


def art_rect(width: int, height: int):
    """정사각형 자리. 잰 화면에서의 자리를 틀 규칙(frame.py)으로 지금 크기에 옮긴다 (창 비율이 달라도 맞는다)."""
    w0, h0 = _REF
    cx = w0 / 2.0 - h0 * 16.0 / 9.0 * ART_CX
    cy = h0 * ART_CY
    half = h0 * ART_SIDE / 2.0
    return tuple(float(v) for v in to_px((cx - half, cy - half, cx + half, cy + half), width, height, _REF, exact=True))


def _box_down(img: Image.Image, left: float, top: float, side: float, n: int) -> np.ndarray:
    """정사각형(left, top, side)을 n x n 칸으로 나눠 칸마다 평균 낸 r,g,b(투명도 가중), a(0~255). 그림 밖은 투명으로 본다."""
    rgba = img.convert("RGBA")
    pad = int(side) + 2
    canvas = Image.new("RGBA", (rgba.width + 2 * pad, rgba.height + 2 * pad), (0, 0, 0, 0))
    canvas.paste(rgba, (pad, pad))
    box = (left + pad, top + pad, left + pad + side, top + pad + side)
    arr = np.asarray(canvas, dtype=np.float32)
    a = Image.fromarray(arr[..., 3]).resize((n, n), Image.BOX, box=box)
    prem = np.stack([np.asarray(Image.fromarray(arr[..., c] * arr[..., 3] / 255.0).resize((n, n), Image.BOX, box=box)) for c in range(3)], axis=-1)
    alpha = np.asarray(a, dtype=np.float32)
    rgb = np.where(alpha[..., None] > 0, prem / np.maximum(alpha[..., None] / 255.0, 1e-6), 0.0)
    return np.concatenate([rgb, alpha[..., None]], axis=-1).astype(np.float32)


def _normalize(v: np.ndarray) -> Optional[np.ndarray]:
    v = v - v.mean()
    norm = float(np.linalg.norm(v))
    if norm < 1.0:
        return None
    return v / norm


def score(frame: Image.Image, art, icon: Image.Image) -> float:
    """팝업 그림이 icon 과 같은 정도(0~1). 1 이면 똑같다. art = (left, top, right, bottom) 정사각형."""
    n, big = ART_SIZE, ART_SIZE + 2 * ART_JITTER
    left, top, right, bottom = art
    w, h = right - left, bottom - top
    side = max(icon.width, icon.height)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(icon.convert("RGBA"), ((side - icon.width) // 2, (side - icon.height) // 2))
    icon_px = _box_down(sq, 0, 0, float(side), n)
    padx, pady = w * ART_JITTER / n, h * ART_JITTER / n
    frame_px = _box_down(frame, left - padx, top - pady, max(w + 2 * padx, h + 2 * pady), big)
    mask = icon_px[..., 3] > 200.0
    if int(mask.sum()) < n:
        return 0.0
    a = _normalize(icon_px[..., :3][mask].reshape(-1))
    if a is None:
        return 0.0
    ys, xs = np.nonzero(mask)
    best = 0.0
    for dy in range(2 * ART_JITTER + 1):
        for dx in range(2 * ART_JITTER + 1):
            b = _normalize(frame_px[ys + dy, xs + dx, :3].reshape(-1))
            if b is not None:
                best = max(best, float(a @ b))
    return best
