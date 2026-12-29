"""게임 숫자 글꼴(좁고 각진 글자)을 글자 모양 맞춤으로 읽기 — Windows OCR 이 이 글꼴 숫자를 놓칠 때의 보조 읽기.

글자 하나하나를 잘라 10x18 칸으로 줄인 뒤 견본과 비교한다. 견본에 없는 숫자(아직 모은 화면에 안 나온 것)나
모양이 충분히 같지 않은 글자가 하나라도 있으면 읽지 않고 None 을 돌려준다 (틀린 숫자를 돌려주지 않는다)."""
from __future__ import annotations

from typing import Callable, List, Optional

import numpy as np
from PIL import Image

GW, GH = 10, 18
MAX_DIST = 0.17  # 같은 숫자끼리 0.015~0.16 (화면 크기·압축에 따라 번짐), 가장 가까운 다른 숫자와는 1.35배 이상 벌어져야 한다
MARGIN = 1.35
MAX_ASPECT_DIFF = 0.12
# 숫자: (글자 모양 10x18 칸을 0~9 로 적은 것, 가로/세로 비)
TEMPLATES = {
    "1": ("005599999999999999999999999999955559999900000999990000099999000009999900000999990000099999000009999900000999990000099999000009999900000999990000099999000009999900000999990000099999", 0.258),
    "2": ("289999998059999999999996556999999200299995000029990000002999000000299900005799970279999960599999900079995200009992000000999200000099920000009992000000999655555599999999999999999999", 0.435),
    "3": ("289999999259999999999996556999997100299951000029990000002999000099999900009999920000558975000000299900000029990000002999000000299901510029997992002999999655899959999999992899999970", 0.435),
    "4": ("999000000099900000009990000000999000000599900001999990003999999100399999910039999997558999999999999999999999991333336999000000399900000039990000003999000000399900000039990000003998", 0.424),
    "5": ("999999999999999999999997555555999000000099900000009990000000999200000099999999995555557999000000599900000059990000005999000000599900000059990290005999999755799999999999900799999970", 0.452),
    "8": ("057999975059999999925999559995599000999559900099955990009995799000999779902799975999999990599999999559995099959990009995799000999559900099955990009995599955999559999999952599999750", 0.471),
    "9": ("599999999599999999999995555999999000099999900009999990000999999555599999999999999999999999000000099900000009990000000999000000099900500009995990000999999955999999999999995999999995", 0.419)
}
_TPL = {d: (np.array([int(c) for c in g], dtype=float).reshape(GH, GW) / 10.0 + 0.05, r) for d, (g, r) in TEMPLATES.items()}


def _glyphs(mask: np.ndarray) -> List[tuple]:
    cols = mask.any(0)
    out, start = [], None
    for i, v in enumerate(list(cols) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            ys = np.where(mask[:, start:i].any(1))[0]
            out.append((start, i, int(ys[0]), int(ys[-1]) + 1))
            start = None
    return out


def read_digits(mask: np.ndarray, glyph_h: Optional[float] = None) -> Optional[int]:
    """mask: 글자 자리가 True 인 2차원 배열. glyph_h: 글자 높이 (알면 크기가 안 맞는 잡티를 걸러낸다)."""
    sg = _glyphs(mask)
    if glyph_h:
        sg = [s for s in sg if 0.8 * glyph_h <= s[3] - s[2] <= 1.25 * glyph_h]
    if not sg or len(sg) > 7:
        return None
    text = ""
    for x0, x1, y0, y1 in sg:
        g = Image.fromarray((mask[y0:y1, x0:x1] * 255).astype(np.uint8)).resize((GW, GH), Image.BOX)
        f = np.asarray(g, dtype=float) / 255.0
        ratio = (x1 - x0) / (y1 - y0)
        ds = sorted((float(np.abs(f - t).mean()), d) for d, (t, r) in _TPL.items() if abs(ratio - r) <= MAX_ASPECT_DIFF)
        if not ds or ds[0][0] > MAX_DIST or (len(ds) > 1 and ds[1][0] < ds[0][0] * MARGIN):
            return None
        best = ds[0][1]
        text += best
    return int(text)


def read_digits_rgb(crop: Image.Image, on: Callable[[np.ndarray], np.ndarray], glyph_h: Optional[float] = None) -> Optional[int]:
    a = np.asarray(crop.convert("RGB")).astype(np.int16)
    return read_digits(on(a), glyph_h)
