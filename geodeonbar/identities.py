"""편성 화면에서 인격 카드 그림(12장)을 잘라 두는 도구. 모바일 거던바와 같은 비율을 쓴다 (이름은 읽지 않고 그림만 저장)."""
from __future__ import annotations

from typing import List, Optional

import numpy as np
from PIL import Image

from .frame import trim_bars

PARTY_SLOTS = 12
COLUMNS = 6
# 2340x1080 실측 (모바일 ScreenLayoutCalculator 와 같은 값)
_FIRST_LEFT = -0.387      # 참조 폭(높이*16/9) 대비, 화면 가운데 기준
_STEP = 0.12578
_CARD_W = 0.11927
_ROW_TOP = (0.14074, 0.47685)  # 화면 높이 대비
_CARD_H = 0.31481
# 카드 안에서 얼굴만 남기는 창 (카드 폭·높이 대비)
_FACE = (0.255, 0.160, 0.800, 0.615)
THUMB_H = 96


def _frame(width: int, height: int):
    """게임이 실제로 그려지는 틀: (높이 h, 세로 가운데 보정)"""
    ref_w, ref_h = 2340.0, 1080.0
    h = float(height) if width * ref_h >= ref_w * height else width * ref_h / ref_w
    return h, (height - h) / 2.0


def card_rect(index: int, width: int, height: int, face: bool = False) -> Optional[tuple]:
    if not 0 <= index < PARTY_SLOTS:
        return None
    h, center = _frame(width, height)
    ref_w = h * 16.0 / 9.0
    col, row = index % COLUMNS, index // COLUMNS
    left = width / 2.0 + (_FIRST_LEFT + _STEP * col) * ref_w
    cw = _CARD_W * ref_w
    top = _ROW_TOP[row] * h + center
    ch = _CARD_H * h
    if face:
        l, t, r, b = left + cw * _FACE[0], top + ch * _FACE[1], left + cw * _FACE[2], top + ch * _FACE[3]
    else:
        l, t, r, b = left, top, left + cw, top + ch
    l, t = max(0, int(round(l))), max(0, int(round(t)))
    r, b = min(width, int(round(r))), min(height, int(round(b)))
    if r - l < 24 or b - t < 24:
        return None
    return (l, t, r, b)


def crop_party(img: Image.Image) -> List[Image.Image]:
    """편성 화면 한 장에서 얼굴 그림 12장을 잘라 낸다 (자를 수 없는 칸이 있으면 빈 리스트)."""
    img, _ = trim_bars(img.convert("RGB"))  # 검은 여백이 있으면 게임 화면만 본다
    out: List[Image.Image] = []
    for i in range(PARTY_SLOTS):
        rc = card_rect(i, img.width, img.height, face=True)
        if rc is None:
            return []
        c = img.crop(rc)
        w = max(1, round(c.width * THUMB_H / c.height))
        out.append(c.resize((w, THUMB_H), Image.LANCZOS))
    return out


def brightness(crops: List[Image.Image]) -> float:
    """잘라 낸 그림이 얼마나 밝은지 (팝업이 화면을 어둡게 덮은 프레임을 거르는 데 쓴다)."""
    if not crops:
        return 0.0
    return float(np.mean([np.asarray(c.convert("L"), dtype=np.float32).mean() for c in crops]))


# 카드 안에서 이름 글자가 있는 자리 (카드 폭·높이 대비). 'Lv' 줄이 조금 섞여도 이름 맞추기에서 걸러진다
_NAME = (0.06, 0.60, 0.97, 0.95)


def name_rect(index: int, width: int, height: int) -> Optional[tuple]:
    rc = card_rect(index, width, height)
    if rc is None:
        return None
    l, t, r, b = rc
    w, h = r - l, b - t
    return (round(l + w * _NAME[0]), round(t + h * _NAME[1]), round(l + w * _NAME[2]), round(t + h * _NAME[3]))
