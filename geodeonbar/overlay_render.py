"""오버레이 이미지를 PIL 로 합성한다 (Tk 와 분리해 두면 테스트/미리보기가 쉽다).

미획득: 원본 아이콘 / 획득: 빨간 틴트 + 빨간 테두리 (원본 GiftOverlayManager 와 동일한 규칙).
배경은 투명색(KEY)으로 채워 두고 창의 -transparentcolor 로 투명 처리한다.
"""
from __future__ import annotations

import math
import os
from functools import lru_cache
from typing import FrozenSet, Optional

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from .repository import Pack, PackRepository

KEY = (1, 2, 3)  # 투명 처리용 키 색상 (실제 UI 에서 쓰지 않는 색)
MAX_ROWS = 8

PANEL = (18, 18, 22)
CELL_OK = (30, 30, 38)
CELL_OK_STROKE = (128, 111, 80)
CELL_GOT = (122, 20, 22)
CELL_GOT_STROKE = (255, 59, 48)
TEXT = (230, 221, 208)
RECO = (255, 214, 64)  # 덱 추천 테두리/이름표
RECO_TEXT = (30, 22, 4)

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
    recommend: bool = False,
) -> Image.Image:
    img = _render_panel(repo, pack, acquired, icon_px)
    return _add_recommend(img, icon_px) if recommend else img


def _add_recommend(img: Image.Image, icon_px: int) -> Image.Image:
    """'덱 추천' 이름표를 위에 붙이고 패널에 굵은 금색 테두리를 두른다."""
    f = _font(max(11, round(icon_px * 0.30)))
    label = "★ 덱 추천 · 이 팩으로 진입"
    l, t, r, b = f.getbbox(label)
    tag_h = (b - t) + 10
    w = max(img.width, (r - l) + 20)
    h = img.height + tag_h
    out = Image.new("RGB", (w, h), KEY)
    d = ImageDraw.Draw(out)
    radius = 8
    d.rounded_rectangle((0, 0, w - 1, tag_h + radius), radius=radius, fill=RECO)
    d.text(((w - (r - l)) / 2 - l, (tag_h - (b - t)) / 2 - t), label, font=f, fill=RECO_TEXT)
    mask = ImageChops.difference(img, Image.new("RGB", img.size, KEY)).convert("L").point(lambda v: 255 if v else 0)
    out.paste(img, ((w - img.width) // 2, tag_h), mask)
    bw = max(3, round(icon_px * 0.06))
    x0 = (w - img.width) // 2
    d.rounded_rectangle((x0, tag_h, x0 + img.width - 1, h - 1), radius=max(6, bw * 2), outline=RECO, width=bw)
    return out


def _render_panel(
    repo: PackRepository,
    pack: Optional[Pack],
    acquired: FrozenSet[str],
    icon_px: int,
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


def render_reco_marks(size, rects, label: str = "★ 추천 팩") -> Image.Image:
    """게임 화면 크기의 투명(KEY) 그림 위에, 추천 카드마다 굵은 금색 테두리와 이름표를 그린다."""
    w, h = size
    img = Image.new("RGB", (w, h), KEY)
    d = ImageDraw.Draw(img)
    bw = max(4, round(h * 0.007))
    f = _font(max(14, round(h * 0.03)))
    l, t, r, b = f.getbbox(label)
    tw, th = (r - l) + 24, (b - t) + 14
    for (x1, y1, x2, y2) in rects:
        out = bw
        box = (x1 - out, y1 - out, x2 + out, y2 + out)
        d.rounded_rectangle(box, radius=round(h * 0.012), outline=RECO, width=bw)
        cx = (x1 + x2) / 2
        ty = max(0, box[1] - th - 2)
        d.rounded_rectangle((cx - tw / 2, ty, cx + tw / 2, ty + th), radius=8, fill=RECO)
        d.text((cx - (r - l) / 2 - l, ty + (th - (b - t)) / 2 - t), label, font=f, fill=RECO_TEXT)
    return img
