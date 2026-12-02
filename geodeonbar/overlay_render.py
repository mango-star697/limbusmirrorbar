"""오버레이 이미지를 PIL 로 합성한다 (Tk 와 분리해 두면 테스트/미리보기가 쉽다).

미획득: 원본 아이콘 / 획득: 빨간 틴트 + 빨간 테두리 (원본 GiftOverlayManager 와 동일한 규칙).
배경은 투명색(KEY)으로 채워 두고 창의 -transparentcolor 로 투명 처리한다.
"""
from __future__ import annotations

import math
import os
from functools import lru_cache
from typing import FrozenSet, Optional

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .repository import Pack, PackRepository

KEY = (1, 2, 3)  # 투명 처리용 키 색상 (실제 UI 에서 쓰지 않는 색)
MAX_ROWS = 8

PANEL = (18, 18, 22)
CELL_OK = (30, 30, 38)
CELL_OK_STROKE = (128, 111, 80)
CELL_GOT = (122, 20, 22)
CELL_GOT_STROKE = (255, 59, 48)
TEXT = (230, 221, 208)

_FONT_CANDIDATES = [
    os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "malgun.ttf"),
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
]


@lru_cache(maxsize=8)
def _font(size: int):
    for path in _FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def icon_size_for_height(game_height: int, scale: float = 1.0) -> int:
    # 기본 크기: 게임 화면 높이의 6.5% (예전 5.0% 보다 30% 크게). 슬라이더 배율을 곱한다
    return max(31, min(180, round(game_height * 0.065 * scale)))


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def render_overlay(
    repo: PackRepository,
    pack: Optional[Pack],
    acquired: FrozenSet[str],
    icon_px: int,
    empty_message: bool = False,
) -> Image.Image:
    pad = _clamp(round(icon_px * 0.16), 4, 10)
    gap = _clamp(round(icon_px * 0.12), 3, 8)
    border = 2
    radius = round(pad * 1.4)

    gifts = pack.gifts if pack else []
    if not gifts:
        text = "고유에깊 없음"
        f = _font(max(11, round(icon_px * 0.36)))
        l, t, r, b = f.getbbox(text)
        w, h = (r - l) + pad * 3, (b - t) + pad * 2
        img = Image.new("RGB", (w, h), KEY)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=PANEL)
        d.text((pad * 1.5 - l, pad - t), text, font=f, fill=TEXT)
        return img

    rows = min(len(gifts), MAX_ROWS)
    cols = math.ceil(len(gifts) / MAX_ROWS)
    cell = icon_px + gap
    w = pad * 2 + cols * cell
    h = pad * 2 + rows * cell
    img = Image.new("RGB", (w, h), KEY)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=PANEL)

    inner = icon_px - border * 2
    for idx, gift in enumerate(gifts):
        row, col = idx % MAX_ROWS, idx // MAX_ROWS
        x = pad + gap // 2 + col * cell
        y = pad + gap // 2 + row * cell
        got = gift.id in acquired
        d.rounded_rectangle(
            (x, y, x + icon_px - 1, y + icon_px - 1),
            radius=max(3, round(icon_px * 0.14)),
            fill=CELL_GOT if got else CELL_OK,
            outline=CELL_GOT_STROKE if got else CELL_OK_STROKE,
            width=border,
        )
        icon = repo.load_gift_icon(gift)
        if icon is not None:
            fitted = ImageOps.fit(icon, (inner, inner), Image.Resampling.LANCZOS)  # CENTER_CROP
            rgb = fitted.convert("RGB")
            if got:
                rgb = Image.blend(rgb, Image.new("RGB", rgb.size, (255, 30, 30)), 0.53)
            img.paste(rgb, (x + border, y + border), fitted.getchannel("A"))
        else:
            # 아이콘 PNG 가 없으면 이름 앞 3글자 배지
            f = _font(max(9, round(icon_px * 0.26)))
            label = gift.name[:3]
            l, t, r, b = f.getbbox(label)
            d.text((x + (icon_px - (r - l)) / 2 - l, y + (icon_px - (b - t)) / 2 - t), label, font=f, fill=TEXT)
    return img
