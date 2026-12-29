"""패스 화면(배틀 패스) 읽기: 오른쪽 아래의 패스 레벨 숫자 · 현재 경험치(켜진 마름모 개수) · 유료 패스 표시('LIMBUS PASS 사용 중').

영역은 게임 화면 높이(H)를 기준으로 오른쪽 가장자리에서 잰 비율이다 (이 UI 는 화면 오른쪽 아래에 붙어 있다).
읽은 값마다 따로 성공/실패를 알려 준다: 일부만 읽혔어도 읽힌 값은 쓰고, 못 읽은 항목만 '확인 필요'로 둔다.
특히 유료 표시를 못 읽었다고 무료로 단정하지 않는다 (무료 판정은 '사용 중'이 아닌 상태 글자가 분명히 읽혔을 때만)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps

from . import digitfont

# 영역 = (오른쪽에서 먼 쪽, 가까운 쪽, 위, 아래) 를 화면 높이 H 로 나눈 값. x = W - 값*H
LEVEL_BOX = (0.500, 0.395, 0.762, 0.835)  # 패스 레벨 숫자 칸
BANNER_BOX = (0.385, 0.075, 0.665, 0.738)  # 'LIMBUS PASS 사용 중'
DIAMOND_Y = (0.772, 0.832)  # 경험치 마름모 줄
DIAMOND_FIRST = 0.353  # 첫 마름모 가운데 (오른쪽에서)
DIAMOND_PITCH = 0.0287
DIAMOND_HALF = 0.0125
DIAMONDS = 10  # 마름모 10칸 = 경험치 10
LIT_MIN = 0.12  # 한 칸에서 금색 픽셀 비율이 이 값 이상이면 켜진 칸


@dataclass
class PassReading:
    level: Optional[int] = None
    xp: Optional[int] = None
    paid: Optional[bool] = None
    banner: str = ""
    level_text: str = ""
    lit: Tuple[float, ...] = ()
    is_pass_screen: bool = False

    @property
    def missing(self) -> List[str]:
        """읽지 못해 확인이 필요한 항목 이름."""
        return [n for n, v in (("패스 레벨", self.level), ("경험치", self.xp), ("유료 패스", self.paid)) if v is None]


def _box(size: Tuple[int, int], b) -> Tuple[int, int, int, int]:
    w, h = size
    return (max(0, round(w - b[0] * h)), max(0, round(b[2] * h)), min(w, round(w - b[1] * h)), min(h, round(b[3] * h)))


def diamond_scores(img: Image.Image) -> List[float]:
    """마름모 10칸 각각의 금색 픽셀 비율."""
    w, h = img.size
    y0, y1 = round(DIAMOND_Y[0] * h), round(DIAMOND_Y[1] * h)
    out = []
    for k in range(DIAMONDS):
        cx = w - (DIAMOND_FIRST - k * DIAMOND_PITCH) * h
        x0, x1 = round(cx - DIAMOND_HALF * h), round(cx + DIAMOND_HALF * h)
        cell = img.crop((max(0, x0), y0, min(w, x1), y1)).convert("RGB")
        a = np.asarray(cell, dtype=np.int16)
        n = a.shape[0] * a.shape[1]
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        gold = (r >= 150) & (g >= 95) & (b <= 120) & (r - b >= 90) & (r >= g)
        out.append(float(gold.sum()) / n if n else 0.0)
    return out


def count_lit(scores: List[float]) -> Optional[int]:
    """켜진 마름모 개수. 켜진 칸은 왼쪽부터 이어져 있어야 한다 (중간이 비면 읽기를 믿지 않는다)."""
    lit = [s >= LIT_MIN for s in scores]
    n = sum(lit)
    if n == 0 and max(scores, default=0) < LIT_MIN / 3:
        return None  # 마름모 줄 자체를 못 찾았다 (다른 화면이거나 가려졌다)
    if lit != [True] * n + [False] * (DIAMONDS - n):
        return None
    return n


def _on_level(a):
    return (a[..., 0] >= 240) & (a[..., 1] >= 230)


def prep_digits(crop: Image.Image) -> Image.Image:
    """레벨 숫자: 가장 밝은 글자 속(흰빛 노랑)만 남겨 검은 글자 흰 바탕으로, 크게 키운다 (OCR 이 읽기 쉽게)."""
    c = crop.convert("RGB")
    mask = Image.new("L", c.size, 255)
    px, mp = c.load(), mask.load()
    for y in range(c.height):
        for x in range(c.width):
            r, g, b = px[x, y]
            if r >= 240 and g >= 230:
                mp[x, y] = 0
    mask = ImageOps.expand(mask, border=8, fill=255)
    return mask.resize((mask.width * 4, mask.height * 4), Image.LANCZOS)


def parse_level(text: str) -> Optional[int]:
    t = (text or "").translate(str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "|": "1", "S": "5", "B": "8"}))
    m = re.findall(r"\d+", t)
    if not m:
        return None
    v = int(max(m, key=len))
    return v if 1 <= v <= 9999 else None


def parse_banner(text: str) -> Tuple[bool, Optional[bool]]:
    """(패스 화면의 표시가 보이는가, 유료 여부). 유료 = '사용 중'이 읽힘. 무료 = 'LIMBUS PASS' 옆에 사용 중이 아닌 상태 글자(구매·활성화 등)가 분명히 읽힘. 그 외는 None."""
    t = re.sub(r"\s+", "", text or "").upper()
    seen = "LIMBUSPASS" in t or "LIMBUSPAS" in t or "IMBUSPASS" in t
    if "사용중" in t or ("사용" in t and "중" in t):
        return True, True
    if seen and re.search(r"구매|구입|활성|해금|업그레이드|BUY|PURCHASE", t):
        return True, False
    return seen, None


def read_pass(img: Image.Image, ocr: Optional[Callable[[Image.Image], str]]) -> PassReading:
    rd = PassReading()
    rd.lit = tuple(diamond_scores(img))
    rd.xp = count_lit(list(rd.lit))
    seen = False
    shape = digitfont.read_digits_rgb(img.crop(_box(img.size, LEVEL_BOX)), _on_level)
    if shape is not None and not (1 <= shape <= 9999):
        shape = None
    if ocr is not None:
        try:
            rd.level_text = ocr(prep_digits(img.crop(_box(img.size, LEVEL_BOX))))
            rd.level = parse_level(rd.level_text)
        except Exception:  # noqa: BLE001
            rd.level = None
        # 레벨 숫자는 Windows OCR 이 자주 놓친다: OCR 이 못 읽었으면 글자 모양 맞춤 결과를 쓰고, 둘이 다르게 읽히면 믿지 않는다
        if shape is not None:
            if rd.level is None:
                rd.level, rd.level_text = shape, rd.level_text or f"(글자 모양 {shape})"
            elif rd.level != shape:
                rd.level = None
        try:
            bn = img.crop(_box(img.size, BANNER_BOX)).convert("RGB")
            rd.banner = ocr(bn.resize((bn.width * 3, bn.height * 3), Image.LANCZOS))
            seen, rd.paid = parse_banner(rd.banner)
        except Exception:  # noqa: BLE001
            seen = False
    rd.is_pass_screen = bool(rd.xp is not None or rd.level is not None or seen)
    return rd
