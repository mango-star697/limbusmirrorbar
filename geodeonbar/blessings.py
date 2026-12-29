"""시작 가호 화면('시지프 별의 가호')에서 10개 가호의 단계(없음 / + / ++)를 읽는다.

카드 아래 '+' '++' 버튼은 고른 쪽이 주황색으로 바뀐다. 글자를 읽지 않고 그 색만 보므로 OCR 에 기대지 않는다.
(화면을 알아보는 데만 제목 글자 '시지프 별의 가호'를 쓴다.)
"""
from __future__ import annotations

from typing import List, Optional

import numpy as np
from PIL import Image

NAMES = ["시작의 별", "쌓여가는 별무리", "성간여행", "쏟아지는 유성우", "쌍성계 상점",
         "위성계 상점", "성운의 총애", "별빛의 인도", "우연한 혜성", "완전한 가능성"]
SUFFIX = ["", "+", "++"]
COLUMNS = 5

# 1469x834 스크린샷(창 틀 포함)에서 잰 값을 게임 화면(창 안쪽, 31px 아래·1px 오른쪽 부터) 기준으로 옮긴 것
_REF_H = 802.0
_REF_CX = 733.5
_REF_W = _REF_H * 16.0 / 9.0
_CARD_CX0, _CARD_STEP = 262.0 - 1.0, 228.0
_ROW_Y = ((396.0 - 31.0, 436.0 - 31.0), (672.0 - 31.0, 710.0 - 31.0))
_PLUS = (-70.0, -20.0)   # 카드 가운데 기준 '+' 버튼 칸
_PLUS2 = (22.0, 72.0)    # '++' 버튼 칸
_TITLE = (150.0 - 1.0, 55.0 - 31.0, 400.0 - 1.0, 110.0 - 31.0)
ORANGE_MIN = 25  # 칸 안의 주황 점이 이보다 많으면 '눌려 있다'


def _to_px(x_ref: float, y_ref: float, width: int, height: int):
    h = float(height)
    ref_w = h * 16.0 / 9.0
    return (width / 2.0 + (x_ref - _REF_CX) / _REF_W * ref_w, y_ref / _REF_H * h)


def title_rect(width: int, height: int) -> tuple:
    x1, y1 = _to_px(_TITLE[0], _TITLE[1], width, height)
    x2, y2 = _to_px(_TITLE[2], _TITLE[3], width, height)
    return (max(0, round(x1)), max(0, round(y1)), min(width, round(x2)), min(height, round(y2)))


def is_title(text: str) -> bool:
    t = "".join((text or "").split())
    return "가호" in t and ("시지프" in t or "별의" in t or "별" in t)


def _count_orange(arr: np.ndarray, box: tuple) -> int:
    l, t, r, b = box
    sub = arr[max(t, 0):b, max(l, 0):r]
    if sub.size == 0:
        return 0
    s = sub.astype(np.int16)
    R, G, B = s[..., 0], s[..., 1], s[..., 2]
    return int(((R > 200) & (G > 110) & (G < 200) & (B < 90)).sum())


def read_levels(img: Image.Image) -> List[int]:
    """카드 10장의 단계 (0 없음, 1 +, 2 ++). 읽을 수 없으면 빈 리스트."""
    img = img.convert("RGB")
    arr = np.asarray(img)
    w, h = img.size
    out: List[int] = []
    for i in range(len(NAMES)):
        col, row = i % COLUMNS, i // COLUMNS
        cx = _CARD_CX0 + _CARD_STEP * col
        y1, y2 = _ROW_Y[row]
        counts = []
        for lo, hi in (_PLUS, _PLUS2):
            xa, ya = _to_px(cx + lo, y1, w, h)
            xb, yb = _to_px(cx + hi, y2, w, h)
            counts.append(_count_orange(arr, (round(xa), round(ya), round(xb), round(yb))))
        plus, plus2 = counts
        scale = (h / _REF_H) ** 2  # 화면이 작으면 점도 그만큼 적게 나온다
        need = max(6, ORANGE_MIN * scale)
        out.append(2 if plus2 >= need and plus2 >= plus else 1 if plus >= need else 0)
    return out


def label(levels: List[int]) -> str:
    """고른 가호만 '시작의 별++, 성간여행+' 처럼."""
    parts = [f"{n}{SUFFIX[min(max(int(v), 0), 2)]}" for n, v in zip(NAMES, levels) if v]
    return ", ".join(parts) if parts else "고른 가호 없음"


def summary(levels: List[int]) -> str:
    """화면에 보여 줄 한 줄 요약. 10개 가호가 모두 같은 단계면 '모든 가호 기본/1강화/2강화', 아니면 ''.
    표시할 때만 만든다 (저장·편집에는 가호별 단계를 그대로 쓴다)."""
    lv = [min(max(int(v), 0), 2) for v in list(levels)[: len(NAMES)]]
    if len(lv) != len(NAMES) or len(set(lv)) != 1:
        return ""
    return ("모든 가호 기본", "모든 가호 1강화", "모든 가호 2강화")[lv[0]]


def display(levels: List[int]) -> str:
    """화면용 설명. 고른 가호는 '쏟아지는 유성우 1강'처럼 단계를 적고, 올리지 않은 가호는 '나머지 노강'으로 묶는다.
    (label 은 저장·분석 상태 줄용 짧은 표기라 그대로 둔다)"""
    lv = [min(max(int(v), 0), 2) for v in list(levels)[: len(NAMES)]]
    words = ("노강", "1강", "2강")
    parts = [f"{n} {words[v]}" for n, v in zip(NAMES, lv) if v]
    if len(lv) > len(parts):
        parts.append("나머지 노강" if parts else "모든 가호 노강")
    return ", ".join(parts)


BONUS_KEYWORD3 = NAMES.index("위성계 상점")  # 입장 때 고른 키워드의 무작위 3등급 기프트
BONUS_RANDOM1 = NAMES.index("완전한 가능성")  # 입장 때 무작위 1등급 기프트


def entry_bonus(levels: List[int]):
    """입장할 때 받는 보너스 기프트 수: (키워드 3등급, 무작위 1등급). 노강 1개, 1강 2개, 2강 3개. 가호를 못 읽었으면 None."""
    lv = [min(max(int(v), 0), 2) for v in list(levels)[: len(NAMES)]]
    if len(lv) != len(NAMES):
        return None
    return lv[BONUS_KEYWORD3] + 1, lv[BONUS_RANDOM1] + 1


def entry_bonus_text(levels: List[int]) -> str:
    b = entry_bonus(levels)
    return f"입장 보너스 기프트: 키워드 3등급 {b[0]}개, 무작위 1등급 {b[1]}개" if b else ""
