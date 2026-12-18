"""위젯 면 그림 모음 (버튼 · 카드 · 체크박스 · 슬라이더 · 스크롤바 · 아이콘).

모양은 모두 assets/ui 의 Sepia Neutral 에셋(skinpng)을 그대로 불러와 크기에 맞춘 것이다. 직접 그리지 않는다.
함수 이름은 예전 그대로라서 theme.py / widgets.py 의 호출은 바뀌지 않는다.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Optional, Tuple

from PIL import Image

from . import skinpng as SP

ACC = "#b8a172"  # manifest accent


def rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


@lru_cache(maxsize=400)
def button_skin(w: int, h: int, variant: str = "normal", state: str = "idle", r: int = 8, icon: Optional[Tuple[str, int, str]] = None) -> Image.Image:
    w, h = max(8, w), max(8, h)
    st = {"idle": "normal", "hover": "hover", "pressed": "pressed", "disabled": "disabled"}[state]
    out = SP.nine(("primary_" if variant == "primary" else "button_") + st, w, h).copy()
    if icon:
        out.alpha_composite(icon_image(*icon), ((w - icon[1]) // 2, (h - icon[1]) // 2))
    return out


@lru_cache(maxsize=64)
def icon_image(name: str, size: int, color: str) -> Image.Image:
    """▶ ⏸ ■ ↺ 아이콘 (에셋: 아이보리 / 골드 두 가지 중 색이 가까운 쪽)."""
    kind = "gold" if sum(rgb(color)) < 640 and rgb(color)[0] > rgb(color)[2] + 30 else "ivory"
    return SP.fit(f"icon_{name}_{kind}", size, size)


@lru_cache(maxsize=64)
def panel_skin(w: int, h: int, fill: str = "", bg: str = "", r: int = 10, pad: int = 10) -> Image.Image:
    return SP.nine("panel", max(26, w), max(26, h))


@lru_cache(maxsize=16)
def check_skin(size: int, checked: bool, hover: bool, bg: str, disabled: bool = False) -> Image.Image:
    name = "checkbox_disabled" if disabled else ("checkbox_checked" if checked else "checkbox_unchecked")
    box = SP.fit(name, size, size)
    pad = Image.new("RGBA", (size + max(4, size // 3), size), rgb(bg) + (0,))  # 글자와 사이 간격
    pad.alpha_composite(box, (0, 0))
    return pad


@lru_cache(maxsize=8)
def knob_skin(d: int, hot: bool) -> Image.Image:
    return SP.fit("slider_thumb_hover" if hot else "slider_thumb_normal", d, d)


@lru_cache(maxsize=8)
def trough_skin(w: int, h: int, groove: int = 4) -> Image.Image:
    """슬라이더 홈: slider_track 을 가로로만 늘려 가운데에 둔다 (캔버스 높이 h)."""
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.alpha_composite(SP.hstretch("slider_track", w, 4), (0, (h - 4) // 2))
    return out


@lru_cache(maxsize=8)
def thumb_skin(w: int, h: int, hot: bool) -> Image.Image:
    """스크롤바 손잡이: 폭은 8, 세로로만 늘림. 칸이 더 넓으면 가운데에 둔다."""
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    tw = min(8, w)
    out.alpha_composite(SP.nine("scrollbar_thumb_hover" if hot else "scrollbar_thumb", tw, max(8, h)), ((w - tw) // 2, 0))
    return out


@lru_cache(maxsize=8)
def vtrough_skin(w: int, h: int) -> Image.Image:
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))
