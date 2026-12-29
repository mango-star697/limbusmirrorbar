"""OCR 영역(ROI) 계산. 원본 ScreenLayoutCalculator.computeOcrRois 의 1:1 포팅.

Unity 16:9 높이 기준 참조 폭(height * 16 / 9)을 중앙/좌/우 앵커에 맞춰 사용하므로
해상도·화면비가 달라도 같은 비율로 인식 영역이 잡힌다.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, NamedTuple


class Rect(NamedTuple):
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top


@dataclass
class OcrRois:
    map_floor_pack: Rect
    floor_label: Rect
    acquire_header: Rect
    acquire_name: Rect
    acquire_icon: Rect
    obs_header: Rect
    obs_slots: List[Rect]
    gift_list_header: Rect
    gift_list_body: Rect
    theme_gift_slots: List[Rect]
    owned_tab_box: Rect
    progress_head: Rect  # '탐사 현황 | ○○의 거울 N층' 줄 (던전 화면 우측 패널)
    progress_pack: Rect  # 그 아래 '팩 이름 [HARD]' 줄
    choice_tags: Optional[Rect] = None  # E.G.O 기프트 선택 화면: 카드 위 '획득 E.G.O 기프트' 딱지 줄
    choice_skip: Optional[Rect] = None  # 그 화면의 '선택하지 않음' 버튼

    def named(self):
        """디버그용 (이름, Rect) 목록."""
        out = [
            ("map_floor_pack", self.map_floor_pack),
            ("floor_label", self.floor_label),
            ("acquire_header", self.acquire_header),
            ("acquire_name", self.acquire_name),
            ("acquire_icon", self.acquire_icon),
            ("obs_header", self.obs_header),
            ("choice_tags", self.choice_tags),
            ("choice_skip", self.choice_skip),
        ]
        out += [(f"obs_slot{i}", r) for i, r in enumerate(self.obs_slots)]
        out += [
            ("gift_list_header", self.gift_list_header),
            ("gift_list_body", self.gift_list_body),
            ("owned_tab_box", self.owned_tab_box),
            ("progress_head", self.progress_head),
            ("progress_pack", self.progress_pack),
        ]
        out += [(f"theme_slot{i}", r) for i, r in enumerate(self.theme_gift_slots)]
        return out


def _round(x: float) -> int:
    # Kotlin roundToInt() 는 .5 를 올림 (파이썬 round 는 banker's rounding)
    return int(math.floor(x + 0.5))


def _clamp(v: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, v))


def compute_ocr_rois(width: int, height: int, safe_left: int = 0, safe_right: int = 0) -> OcrRois:
    w = float(width)
    h = float(height)
    cx = w / 2.0
    ref_w = h * (16.0 / 9.0)

    def rect(x1: float, y1: float, x2: float, y2: float) -> Rect:
        left = _clamp(_round(x1), 0, max(width - 1, 0))
        top = _clamp(_round(y1), 0, max(height - 1, 0))
        right = _clamp(_round(x2), left + 1, max(width, left + 1))
        bottom = _clamp(_round(y2), top + 1, max(height, top + 1))
        return Rect(left, top, right, bottom)

    # 1) 던전 맵 좌측 상단: 'N층 탐사 중' + '테마팩 이름'
    map_floor_pack = rect(0, h * 0.02, safe_left + h * 0.65, h * 0.46)

    # 'N층 탐사 중' 한 줄만 (어둡고 깜빡여서 따로 읽는다)
    floor_label = rect(0, h * 0.10, safe_left + h * 0.42, h * 0.175)

    # 2) 기프트 획득 팝업 헤더 / 이름 배지 (중앙 기준)
    acquire_header = rect(cx - ref_w * 0.25, h * 0.14, cx + ref_w * 0.25, h * 0.31)
    # 이름 배지만 (실제 화면에서 가로 -0.242~-0.106, 세로 0.558~0.684). 넓게 잡으면 뒤쪽 상점 글자가 섞인다
    acquire_name = rect(cx - ref_w * 0.25, h * 0.55, cx - ref_w * 0.10, h * 0.695)
    # 이름 위쪽의 기프트 아이콘 (이름 글자를 못 읽을 때 그림으로 맞춰 본다. E.G.O 합성 화면의 획득 팝업도 같은 자리)
    acquire_icon = rect(cx - ref_w * 0.2228, h * 0.3277, cx - ref_w * 0.1219, h * 0.5071)

    # 2.5) E.G.O 기프트 선택 화면 (카드 3장): 카드 위 '획득 E.G.O 기프트' 딱지 줄, 오른쪽 아래 '선택하지 않음' 버튼
    choice_tags = rect(cx - ref_w * 0.215, h * 0.222, cx + ref_w * 0.215, h * 0.255)
    choice_skip = rect(cx + ref_w * 0.16, h * 0.745, cx + ref_w * 0.30, h * 0.84)

    # 3) 시작 기프트 관측 화면 우측 패널 (우측 기준)
    right_anchor = w - safe_right
    obs_header = rect(right_anchor - h * 0.84, h * 0.135, right_anchor - h * 0.30, h * 0.225)
    obs_slots = [
        rect(right_anchor - h * 0.63, h * 0.235, right_anchor - h * 0.12, h * 0.305),
        rect(right_anchor - h * 0.63, h * 0.425, right_anchor - h * 0.12, h * 0.495),
        rect(right_anchor - h * 0.63, h * 0.615, right_anchor - h * 0.12, h * 0.685),
    ]

    # 4) 보유 E.G.O 기프트 화면
    gift_list_header = rect(cx - ref_w * 0.20, h * 0.05, cx + ref_w * 0.35, h * 0.25)
    gift_list_body = rect(cx - ref_w * 0.28, h * 0.21, cx + ref_w * 0.04, h * 0.36)

    slot_start_x = cx + ref_w * 0.003
    slot_start_y = h * 0.357
    slot_size = h * 0.128
    step_x = h * 0.148
    step_y = h * 0.148
    theme_slots: List[Rect] = []
    for r in range(2):
        for c in range(5):
            sx = slot_start_x + c * step_x
            sy = slot_start_y + r * step_y
            theme_slots.append(rect(sx, sy, sx + slot_size, sy + slot_size))

    owned_tab_box = rect(cx - ref_w * 0.015, h * 0.155, cx + ref_w * 0.095, h * 0.225)

    # 5) 던전 입구 화면 우측 '탐사 현황' 패널 (우측 기준). 판 도중에 켜도 층과 팩을 알 수 있다
    progress_head = rect(right_anchor - h * 0.526, h * 0.205, right_anchor - h * 0.086, h * 0.255)
    progress_pack = rect(right_anchor - h * 0.49, h * 0.262, right_anchor - h * 0.12, h * 0.315)

    return OcrRois(
        map_floor_pack=map_floor_pack,
        floor_label=floor_label,
        acquire_header=acquire_header,
        acquire_name=acquire_name,
        acquire_icon=acquire_icon,
        obs_header=obs_header,
        obs_slots=obs_slots,
        gift_list_header=gift_list_header,
        gift_list_body=gift_list_body,
        theme_gift_slots=theme_slots,
        owned_tab_box=owned_tab_box,
        progress_head=progress_head,
        progress_pack=progress_pack,
        choice_tags=choice_tags,
        choice_skip=choice_skip,
    )


def owned_modal_slots(width: int, height: int, rows: int = 3, cols: int = 5) -> List[Rect]:
    """왼쪽 위 상자 버튼으로 여는 '보유 E.G.O 기프트' 창의 기프트 칸 (PC 창 실측: 높이 847 기준 칸 89, 가로 간격 105, 세로 간격 94)."""
    h = float(height)
    left0 = width / 2.0 - h * 0.0071
    top0 = h * 0.3388
    size, sx, sy = h * 0.105, h * 0.124, h * 0.111
    out: List[Rect] = []
    for r in range(rows):
        for c in range(cols):
            x, y = left0 + c * sx, top0 + r * sy
            out.append(Rect(_round(x), _round(y), _round(x + size), _round(y + size)))
    return out


# ---- 테마팩 선택 화면 ('N층 테마팩 선택' + 카드 5장) ----
PACK_SELECT_SLOTS = 5
_SLOT_STEP = 0.2855  # 카드 가운데끼리의 간격 (화면 높이 기준)


def pack_select_title(width: int, height: int) -> Rect:
    h, cx = float(height), width / 2.0
    return _free_rect(width, height, cx - 0.22 * h, 0.135 * h, cx + 0.22 * h, 0.215 * h)


def pack_select_slots(width: int, height: int, count: int = PACK_SELECT_SLOTS):
    """카드 자리: [(카드 전체 Rect, 카드 아래 팩 이름 Rect), ...] (왼쪽부터). count 는 5장 또는 3장(가운데 세 장, 조금 오른쪽)."""
    h, cx = float(height), width / 2.0
    out = []
    ks = range(-1, 2) if count == 3 else range(-(PACK_SELECT_SLOTS // 2), PACK_SELECT_SLOTS // 2 + 1)
    shift = 0.0165 * h if count == 3 else 0.0
    for k in ks:
        c = cx + k * _SLOT_STEP * h + shift
        card = _free_rect(width, height, c - 0.125 * h, 0.265 * h, c + 0.125 * h, 0.72 * h)
        name = _free_rect(width, height, c - 0.135 * h, 0.595 * h, c + 0.135 * h, 0.668 * h)
        out.append((card, name))
    return out


def _free_rect(width: int, height: int, x1: float, y1: float, x2: float, y2: float) -> Rect:
    left = _clamp(_round(x1), 0, max(width - 1, 0))
    top = _clamp(_round(y1), 0, max(height - 1, 0))
    right = _clamp(_round(x2), left + 1, max(width, left + 1))
    bottom = _clamp(_round(y2), top + 1, max(height, top + 1))
    return Rect(left, top, right, bottom)
