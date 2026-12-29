"""Sepia Neutral UI 에셋(assets/ui/2x/*.webp)을 그대로 불러서 위젯 크기에 맞춰 쓰는 도구.

에셋은 고치지 않는다. 9-slice(네 모서리는 그대로, 가운데만 늘림)와 가로/세로 늘이기, 비율 유지 축소만 한다.
200% 원본을 불러 2배 크기에서 조립한 뒤 절반으로 줄여서 쓰므로 모서리가 또렷하다. 불러온 그림과 조립 결과는 크기별로 캐시한다.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Tuple

from PIL import Image

from .stopwatch_assets import asset_path

T = 2  # 쓰는 원본 배율 (assets/ui/2x)

# manifest.json 의 nine_slice_dip (left, top, right, bottom). 같은 값이라 한 숫자로 둔다.
MARGIN = {
    "panel": 12, "preview_surface": 10, "input_default": 9, "input_focus": 9,
    "button_normal": 10, "button_hover": 10, "button_pressed": 10, "button_disabled": 10,
    "primary_normal": 10, "primary_hover": 10, "primary_pressed": 10, "primary_disabled": 10,
    "segment_track": 10, "segment_selected": 9, "list_selected": 8, "list_hover": 8,
    "glass_window_compat": 16, "glass_panel_compat": 13, "glass_toolbar_compat": 11,
    "glass_input_normal_compat": 9, "glass_input_focus_compat": 9, "glass_input_normal_rgba": 9, "glass_input_focus_rgba": 9, "glass_panel_rgba": 13, "glass_list_selected_rgba": 8, "glass_list_hover_rgba": 8, "glass_input_disabled_compat": 9,
    "glass_button_normal_compat": 9, "glass_button_hover_compat": 9, "glass_button_pressed_compat": 9, "glass_button_disabled_compat": 9,
    "glass_list_selected_compat": 8, "glass_list_hover_compat": 8,
    "glass_slider_track": 2, "glass_slider_fill": 2, "glass_scrollbar_thumb": 4, "glass_scrollbar_thumb_hover": 4,
    "slider_track": 2, "slider_fill": 2, "scrollbar_thumb": 4, "scrollbar_thumb_hover": 4, "tab_indicator": 1,
}


@lru_cache(maxsize=128)
def load(name: str) -> Image.Image:
    pack = "ui_glass" if name.startswith("glass_") else "ui"  # Glass Overlay 팩은 합성 기프트 창 전용
    return Image.open(asset_path(f"{pack}/{T}x/{name}.webp")).convert("RGBA")


@lru_cache(maxsize=512)
def nine(name: str, w: int, h: int, margin: int = 0) -> Image.Image:
    """9-slice 로 w x h(px) 크기를 만든다."""
    src = load(name)
    m = margin or MARGIN.get(name, 8)
    W, H = max(2, w) * T, max(2, h) * T
    mx = min(m * T, W // 2, src.width // 2)
    my = min(m * T, H // 2, src.height // 2)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sw, sh = src.width, src.height
    xs = [(0, mx, 0, mx), (mx, W - mx, mx, sw - mx), (W - mx, W, sw - mx, sw)]
    ys = [(0, my, 0, my), (my, H - my, my, sh - my), (H - my, H, sh - my, sh)]
    for dy0, dy1, sy0, sy1 in ys:
        for dx0, dx1, sx0, sx1 in xs:
            if dx1 <= dx0 or dy1 <= dy0 or sx1 <= sx0 or sy1 <= sy0:
                continue
            piece = src.crop((sx0, sy0, sx1, sy1))
            if piece.size != (dx1 - dx0, dy1 - dy0):
                piece = piece.resize((dx1 - dx0, dy1 - dy0), Image.LANCZOS)
            out.paste(piece, (dx0, dy0))
    return out.resize((max(2, w), max(2, h)), Image.LANCZOS)


@lru_cache(maxsize=256)
def fit(name: str, w: int, h: int) -> Image.Image:
    """종횡비를 유지하지 않고 지정 크기로 줄인다 (아이콘 · 체크박스 · 손잡이 · 로고처럼 정사각 에셋용)."""
    return load(name).resize((max(1, w), max(1, h)), Image.LANCZOS)


@lru_cache(maxsize=64)
def hstretch(name: str, w: int, h: int) -> Image.Image:
    """높이는 그대로, 가로로만 늘린다 (슬라이더 트랙 · 탭 선)."""
    return nine(name, w, h, MARGIN.get(name, 2))


@lru_cache(maxsize=32)
def tiled(name: str, w: int, h: int, bg: str) -> Image.Image:
    """타일을 반복해서 w x h 면을 만든다 (점 격자). bg 색 위에 올린 불투명 그림."""
    tile = load(name)
    base = Image.new("RGBA", (w * T, h * T), bg)
    for y in range(0, h * T, tile.height):
        for x in range(0, w * T, tile.width):
            base.alpha_composite(tile, (x, y))
    return base.resize((w, h), Image.LANCZOS)


def dip_size(name: str) -> Tuple[int, int]:
    s = load(name).size
    return s[0] // T, s[1] // T
