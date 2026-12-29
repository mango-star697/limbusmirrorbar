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
    label = "★ 이 팩으로 진입 (덱 추천)"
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


BRASS = (224, 190, 125)  # 추천 책갈피 글자/모서리 황동색
BRASS_DIM = (107, 91, 64)  # 책갈피 테두리
INK = (23, 23, 21)  # 책갈피 먹색 바탕
_REF_H = 760  # 시안 기준 게임 화면 높이


def render_reco_marks(size, rects, label: str = "추천") -> Image.Image:
    """게임 화면 크기의 투명(KEY) 그림 위에, 추천 카드마다 좌상단 바로 위 먹색 '추천' 책갈피와
    네 모서리의 짧은 황동색 선(2px)을 그린다. 책갈피·글자 크기는 화면 높이 배율만 따르고,
    카드 크기에는 영향받지 않는다. 모서리 선은 카드 경계에 맞춘다."""
    w, h = size
    s = h / _REF_H
    img = Image.new("RGB", (w, h), KEY)
    d = ImageDraw.Draw(img)
    th = max(2, round(2 * s))
    ln = max(8, round(16 * s))
    f = _font(max(11, round(15 * s)))
    l, t, r, b = f.getbbox(label)
    tab_h = max(18, round(25 * s))
    pad = round(9 * s)
    ic_w, ic_h = max(5, round(8 * s)), max(8, round(12 * s))
    gap = round(8 * s)
    tab_w = pad + ic_w + gap + (r - l) + pad
    cut = max(4, round(7 * s))
    for (x1, y1, x2, y2) in rects:
        x2 -= 1
        y2 -= 1
        for (cx, cy, dx, dy) in ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)):
            for col, grow in (((12, 11, 10), 1), (BRASS, 0)):
                g = grow
                # 가로선
                xa, xb = sorted((cx, cx + dx * ln))
                ya = cy if dy > 0 else cy - th + 1
                d.rectangle((xa - g, ya - g, xb + g, ya + th - 1 + g), fill=col)
                # 세로선
                ya2, yb2 = sorted((cy, cy + dy * ln))
                xa2 = cx if dx > 0 else cx - th + 1
                d.rectangle((xa2 - g, ya2 - g, xa2 + th - 1 + g, yb2 + g), fill=col)
        tx0 = x1 - round(3 * s)
        ty1 = y1 - round(2 * s)
        ty0 = ty1 - tab_h
        if ty0 < 0:
            ty0, ty1 = 0, tab_h
        tx1 = tx0 + tab_w
        d.polygon([(tx0, ty0), (tx1 - cut, ty0), (tx1, ty0 + cut), (tx1, ty1), (tx0, ty1)], fill=INK, outline=BRASS_DIM)
        ix = tx0 + pad
        iy = ty0 + (tab_h - ic_h) // 2
        d.polygon([(ix, iy), (ix + ic_w, iy), (ix + ic_w, iy + ic_h), (ix + ic_w / 2, iy + ic_h * 0.7), (ix, iy + ic_h)], fill=BRASS)
        d.text((ix + ic_w + gap - l, ty0 + (tab_h - (b - t)) / 2 - t), label, font=f, fill=(236, 226, 205))
    return img


# 상점 아래 줄 수감자 초상화 12칸 (모바일 ScreenLayoutCalculator.shopSinnerBarRect 와 같은 비율, 게임 화면 높이 기준)
SHOP_SINNER_FIRST_LEFT = 0.1037
SHOP_SINNER_PITCH = 0.1296
SHOP_BAR_TOP, SHOP_BAR_BOTTOM = 0.950, 0.991


def shop_slot_rects(size):
    """게임 화면 크기 (w, h) -> 상점 아래 줄 수감자 12칸의 (x1, y1, x2, y2). 16:9 화면이 가운데에 놓이는 것으로 본다."""
    w, h = size
    ref_w = h * 16 / 9
    left = w / 2 - ref_w / 2 + h * SHOP_SINNER_FIRST_LEFT
    pitch = h * SHOP_SINNER_PITCH
    top, bottom = round(h * SHOP_BAR_TOP), round(h * SHOP_BAR_BOTTOM)
    return [(round(left + k * pitch), top, round(left + (k + 1) * pitch) - max(2, round(h * 0.004)), bottom) for k in range(12)]


def render_skill_targets(size, skills) -> Image.Image:
    """상점에서 목표를 정한 수감자 초상화 바로 아래에 '목표  Ⅰ 1  Ⅱ 2  Ⅲ 3' 띠를 그린다 (게임 화면 크기의 투명 그림).
    정하지 않은 수감자 자리는 비워 두고, 초상화·클릭 영역(위쪽)은 가리지 않는다."""
    w, h = size
    img = Image.new("RGB", (w, h), KEY)
    d = ImageDraw.Draw(img)
    from . import skilltargets as ST

    for k, (x1, y1, x2, y2) in enumerate(shop_slot_rects(size)):
        c = skills[k] if k < len(skills) else None
        if c is None:
            continue
        d.rounded_rectangle((x1, y1, x2, y2), radius=max(3, round(h * 0.006)), fill=INK, outline=BRASS_DIM)
        # 칸이 좁으면 간격을 줄인 꼴로 바꿔서라도 글자를 키운다: 목표  Ⅰ 1  Ⅱ 2  Ⅲ 3 -> 목표 Ⅰ 1 Ⅱ 2 Ⅲ 3 -> 목표 Ⅰ1 Ⅱ2 Ⅲ3
        avail = (x2 - x1) - 8
        cap = max(10, round(h * 0.0185))
        best = None
        for text in (ST.overlay_text(c), "목표 " + " ".join(f"{r} {n}" for r, n in zip(ST.ROMAN, c)), "목표 " + " ".join(f"{r}{n}" for r, n in zip(ST.ROMAN, c))):
            size_px = cap
            while size_px > 8 and _font(size_px).getlength(text) > avail:
                size_px -= 1
            if best is None or size_px > best[0]:
                best = (size_px, text)
        size_px, text = best
        f = _font(size_px)
        l, t, r, b = f.getbbox(text)
        d.text((x1 + ((x2 - x1) - (r - l)) / 2 - l, y1 + ((y2 - y1) - (b - t)) / 2 - t), text, font=f, fill=(236, 226, 205))
    return img
