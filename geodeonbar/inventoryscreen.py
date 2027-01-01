"""인벤토리 → 소모품 화면에서 '시즌 자아 파편 선택 상자' 수량 읽기.

고정 좌표 대신 상자 아이콘을 먼저 찾고(밝기 무늬 맞춤), 같은 칸의 수량만 읽는다.
아이콘이 안 보이거나 숫자가 불확실하면 None 을 돌려준다 (0개로 처리하지 않는다)."""
from __future__ import annotations

import base64
import io
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps

from . import digitfont
from .frame import fit

# 기준 화면 높이 850 (클라이언트 영역) 에서 아이콘 118x74 를 절반으로 줄인 그림
_TPL_B64 = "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"
_TPL_FULL = (118, 74)
_REF_H = 850.0
# 아이콘 왼쪽 위 기준 수량 글자 영역 (기준 크기 픽셀): x0, y0, x1, y1
_NUM_BOX = (-15, 72, 132, 120)
MIN_SCORE = 0.8  # 무늬 맞춤 점수가 이보다 낮으면 '안 보임'
_SCALES = (0.8, 0.9, 1.0, 1.12, 1.25)


@dataclass
class BoxReading:
    count: Optional[int] = None
    found: bool = False
    score: float = 0.0
    pos: Optional[Tuple[int, int]] = None
    text: str = ""
    detail: str = ""  # OCR 원문 · 글자 모양 결과 · 판정 근거 (진단 로그용)


def _template() -> Image.Image:
    return Image.open(io.BytesIO(base64.b64decode(_TPL_B64))).convert("L")


def _ncc(img: np.ndarray, tpl: np.ndarray) -> Tuple[float, Tuple[int, int]]:
    """정규화 상호상관의 최댓값과 위치 (FFT)."""
    ih, iw = img.shape
    th, tw = tpl.shape
    if th >= ih or tw >= iw:
        return 0.0, (0, 0)
    t = tpl - tpl.mean()
    tn = np.sqrt((t * t).sum())
    if tn < 1e-6:
        return 0.0, (0, 0)
    sh, sw = ih + th, iw + tw
    fi = np.fft.rfft2(img, (sh, sw))
    ft = np.fft.rfft2(t[::-1, ::-1], (sh, sw))
    corr = np.fft.irfft2(fi * ft, (sh, sw))[th - 1 : ih, tw - 1 : iw]
    ii = np.pad(img, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    i2 = np.pad(img * img, ((1, 0), (1, 0))).cumsum(0).cumsum(1)

    def box(a):
        return a[th:, tw:] - a[:-th, tw:] - a[th:, :-tw] + a[:-th, :-tw]

    n = th * tw
    s1, s2 = box(ii), box(i2)
    var = np.maximum(s2 - s1 * s1 / n, 1e-6)
    ncc = corr / (np.sqrt(var) * tn)
    y, x = np.unravel_index(int(np.argmax(ncc)), ncc.shape)
    return float(ncc[y, x]), (int(x), int(y))


def find_box_icon(img: Image.Image) -> Tuple[float, Optional[Tuple[int, int, float]]]:
    """(점수, (x, y, 배율)) — 위치는 img 좌표의 아이콘 왼쪽 위, 배율은 기준 크기 대비."""
    g = img.convert("L")
    base = fit(img.width, img.height)[0] / _REF_H
    tpl0 = _template()
    best = (0.0, None)
    for s in _SCALES:
        k = base * s
        half = 0.5 * k  # 템플릿은 절반 크기 그림, 이미지도 절반으로 줄여 비교
        small = g.resize((max(8, round(g.width * 0.5)), max(8, round(g.height * 0.5))), Image.BILINEAR)
        tw, th = max(8, round(tpl0.width * k)), max(8, round(tpl0.height * k))
        tpl = tpl0.resize((tw, th), Image.BILINEAR)
        score, (x, y) = _ncc(np.asarray(small, dtype=np.float64), np.asarray(tpl, dtype=np.float64))
        if score > best[0]:
            best = (score, (x * 2, y * 2, k))
    return best


def trim_pad(m: Image.Image, pad: int = 40) -> Image.Image:
    """글자 부분만 잘라 사방에 여백을 준다 (OCR 이 한 덩어리 글자로 읽기 쉽게)."""
    bb = ImageOps.invert(m.convert("L")).getbbox()
    return ImageOps.expand(m.crop(bb) if bb else m, border=pad, fill=255)


_GLYPH_H = 31.0  # 기준 크기에서 수량 숫자 높이


def _on_count(a):
    return (a[..., 0] >= 190) & (a[..., 1] >= 170) & (a[..., 2] >= 130)


def prep_count(crop: Image.Image) -> Image.Image:
    """수량 글자(밝은 살구색)만 남겨 검은 글자 흰 바탕으로 키운다."""
    a = np.asarray(crop.convert("RGB"))
    on = (a[..., 0] >= 190) & (a[..., 1] >= 170) & (a[..., 2] >= 130)
    m = Image.fromarray(np.where(on, 0, 255).astype(np.uint8), "L")
    m = m.resize((m.width * 4, m.height * 4), Image.LANCZOS)
    return trim_pad(m)


def parse_count(text: str) -> Optional[int]:
    import re

    t = (text or "").translate(str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "|": "1", "S": "5", ",": "", ".": "", " ": ""}))
    m = re.fullmatch(r"\D*(\d{1,7})\D*", t.strip())
    return int(m.group(1)) if m else None


def read_selection_box(img: Image.Image, ocr: Optional[Callable[[Image.Image], str]]) -> BoxReading:
    score, hit = find_box_icon(img)
    rd = BoxReading(score=score)
    if hit is None or score < MIN_SCORE:
        return rd
    x, y, k = hit
    rd.found, rd.pos = True, (x, y)
    x0, y0, x1, y1 = _NUM_BOX
    box = (max(0, round(x + x0 * k)), max(0, round(y + y0 * k)), min(img.width, round(x + x1 * k)), min(img.height, round(y + y1 * k)))
    crop = img.crop(box)
    shape = digitfont.read_shape_rgb(crop, _on_count, _GLYPH_H * k)
    ocr_text, ocr_val = "", None
    if ocr is not None:
        try:
            ocr_text = ocr(prep_count(crop))
            ocr_val = parse_count(ocr_text)
        except Exception:  # noqa: BLE001
            pass
    rd.text = ocr_text
    # 이 게임 글꼴 숫자는 Windows OCR 이 자주 놓친다: OCR 과 글자 모양 결과를 신뢰도로 견줘 믿을 만한 쪽만 쓰고, 못 정하면 None (기존 값 유지)
    rd.count, rd.detail = digitfont.decide(ocr_text, ocr_val, shape)
    digitfont.learn(shape, ocr_text)
    return rd
