"""거울 던전 시작 때 나오는 두 화면에서 오른쪽 '선택한 E.G.O 기프트' 3칸을 읽는다.

- 시작 선택 화면: 왼쪽에 키워드 보관함(화상·출혈·…)이 늘어서 있고, 오른쪽 패널에 그 키워드의 기프트 3개가 나온다.
- 기프트 관측 화면: 위 왼쪽에 'E.G.O 기프트 관측' 제목, 오른쪽 패널에 고른 기프트가 나온다.
두 화면 모두 칸 위치를 1467x802 화면에서 잰 값을 게임 화면 틀(16:9)에 대한 비율로 바꿔 쓴다.
"""
from __future__ import annotations

from typing import List, Tuple

from .layout import Rect

REF_W, REF_H = 1467.0, 802.0

Box = Tuple[float, float, float, float]  # (왼, 위, 오른, 아래) 1467x802 기준 값


def _frame(width: int, height: int) -> Tuple[float, float, float]:
    """게임 화면이 실제로 그려지는 틀: (틀 높이, 세로 가운데 보정, 틀 너비)"""
    ref_w, ref_h = 2340.0, 1080.0
    h = float(height) if width * ref_h >= ref_w * height else width * ref_h / ref_w
    return h, (height - h) / 2.0, h * 16.0 / 9.0


def scale_box(box: Box, width: int, height: int) -> Rect:
    """1467x802 화면에서 잰 값을 현재 화면 크기로 옮긴다 (게임이 화면 틀 안에서 그리는 방식 그대로)."""
    rh, rc, rfw = _frame(int(REF_W), int(REF_H))
    h, center, fw = _frame(width, height)
    cx = width / 2.0
    l, t, r, b = box
    x1 = cx + (l - REF_W / 2.0) / rfw * fw
    x2 = cx + (r - REF_W / 2.0) / rfw * fw
    y1 = (t - rc) / rh * h + center
    y2 = (b - rc) / rh * h + center
    return Rect(max(0, int(round(x1))), max(0, int(round(y1))), min(width, int(round(x2))), min(height, int(round(y2))))


class GiftScreen:
    def __init__(self, name: str, header: Box, names: List[Box], icons: List[Box], title: "Box | None" = None):
        self.name, self.header, self.names, self.icons, self.title = name, header, names, icons, title

    def rects(self, width: int, height: int):
        s = lambda b: scale_box(b, width, height)  # noqa: E731
        return (s(self.header), [s(b) for b in self.names], [s(b) for b in self.icons], s(self.title) if self.title else None)


def _rows(x1: float, x2: float, top0: float, step: float, dy1: float, dy2: float) -> List[Box]:
    return [(x1, top0 + step * i + dy1, x2, top0 + step * i + dy2) for i in range(3)]


# 기프트 관측 화면 (제목 'E.G.O 기프트 관측')
OBS = GiftScreen(
    "observe",
    header=(975, 168, 1200, 204),
    names=_rows(1065, 1349, 237, 127.5, -4, 26),
    icons=_rows(971, 1061, 237, 127.5, 2, 94),
    title=(169, 34, 389, 72),
)

# 시작 선택 화면 (왼쪽에 키워드 보관함)
START = GiftScreen(
    "start_pick",
    header=(900, 155, 1140, 195),
    names=_rows(996, 1330, 247, 121.5, -4, 26),
    icons=_rows(897, 992, 247, 121.5, -6, 88),
)
