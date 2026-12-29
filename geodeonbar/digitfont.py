"""게임 숫자 글꼴(좁고 각진 글자)을 글자 모양 맞춤으로 읽기 — Windows OCR 이 이 글꼴 숫자를 놓칠 때의 보조 읽기.

글자 하나하나를 잘라 10x18 칸으로 줄인 뒤 견본과 비교한다. 결과에는 신뢰도(0~1)가 붙고, OCR 결과와 다르면 신뢰도를 견줘서
충분히 앞선 쪽만 쓴다 (decide). 견본에 없는 숫자는 읽지 않고(None), OCR 이 읽어 준 숫자와 모양이 같은 표본을 두 번 보면
데이터 폴더의 digit_learned.json 에 견본으로 배워 둔다 (0~9 가 다 모일 때까지 조금씩 늘어난다)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

GW, GH = 10, 18
MAX_DIST = 0.17  # 같은 숫자끼리 0.015~0.16 (화면 크기·압축에 따라 번짐), 가장 가까운 다른 숫자와는 1.35배 이상 벌어져야 한다
MARGIN = 1.35
MAX_ASPECT_DIFF = 0.12
OCR_CLEAN_CONF = 0.7  # OCR 이 숫자만 깔끔히 돌려줬을 때의 신뢰도 (OCR 은 신뢰도를 주지 않아 고정값), 글자가 섞였으면 0.4
OCR_NOISY_CONF = 0.4
CONF_GAP = 0.25  # 둘이 다르게 읽혔을 때 한쪽을 쓰려면 신뢰도가 이만큼 앞서야 한다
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

def _g2a(g: str) -> np.ndarray:
    return np.array([int(c) for c in g], dtype=float).reshape(GH, GW) / 10.0 + 0.05


_BASE: Dict[str, List[Tuple[np.ndarray, float]]] = {d: [(_g2a(g), r)] for d, (g, r) in TEMPLATES.items()}
_user_file: Optional[Path] = None
_learned: Dict[str, List[Tuple[np.ndarray, float]]] = {}
_pending: Dict[str, List[dict]] = {}


def _templates() -> Dict[str, List[Tuple[np.ndarray, float]]]:
    out = {d: list(v) for d, v in _BASE.items()}
    for d, v in _learned.items():
        out.setdefault(d, []).extend(v)
    return out


def _grid_str(f: np.ndarray) -> str:
    return "".join("0123456789"[min(9, int(v * 10))] for v in f.ravel())


def configure(data_dir) -> None:
    """배운 견본을 두는 파일 위치를 정하고 불러온다 (없거나 깨졌으면 그냥 비어 있는 채로)."""
    global _user_file
    _user_file = Path(data_dir) / "digit_learned.json"
    _learned.clear()
    _pending.clear()
    try:
        raw = json.loads(_user_file.read_text(encoding="utf-8"))
        for d, lst in (raw.get("learned") or {}).items():
            for e in lst:
                if d in "0123456789" and len(e["g"]) == GW * GH:
                    _learned.setdefault(d, []).append((_g2a(e["g"]), float(e["r"])))
        for d, lst in (raw.get("pending") or {}).items():
            _pending[d] = [e for e in lst if len(e.get("g", "")) == GW * GH][:3]
    except (OSError, ValueError, KeyError, TypeError):
        pass


def _persist() -> None:
    if _user_file is None:
        return
    try:
        data = {"learned": {d: [{"g": _grid_str(a - 0.05), "r": r} for a, r in v] for d, v in _learned.items()}, "pending": _pending}
        _user_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def learned_digits() -> str:
    return "".join(sorted(set(_BASE) | set(_learned)))


@dataclass
class Glyph:
    digit: Optional[str]
    dist: float
    margin: float
    conf: float
    ratio: float
    grid: np.ndarray = field(repr=False, default=None)


@dataclass
class Shape:
    value: Optional[int] = None
    conf: float = 0.0
    glyphs: List[Glyph] = field(default_factory=list)

    def describe(self) -> str:
        if not self.glyphs:
            return "글자 못 찾음"
        gs = " ".join(f"{g.digit or '?'}(거리 {g.dist:.2f}, 격차 {g.margin:.1f}배)" for g in self.glyphs)
        return f"{self.value if self.value is not None else '읽지 못함'} 신뢰 {self.conf:.2f} [{gs}]"


def _glyph_boxes(mask: np.ndarray) -> List[tuple]:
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


_glyphs = _glyph_boxes  # 예전 이름


def _glyph_conf(dist: float, margin: float) -> float:
    return 0.4 * max(0.0, 1 - dist / MAX_DIST) + 0.6 * min(1.0, max(0.0, (margin - 1) / 0.8))


def read_shape(mask: np.ndarray, glyph_h: Optional[float] = None) -> Shape:
    """mask: 글자 자리가 True 인 2차원 배열. glyph_h: 글자 높이 (알면 크기가 안 맞는 잡티를 걸러낸다)."""
    sg = _glyph_boxes(mask)
    if glyph_h:
        sg = [s for s in sg if 0.8 * glyph_h <= s[3] - s[2] <= 1.25 * glyph_h]
    rd = Shape()
    if not sg or len(sg) > 7:
        return rd
    tpls = _templates()
    ok = True
    for x0, x1, y0, y1 in sg:
        g = Image.fromarray((mask[y0:y1, x0:x1] * 255).astype(np.uint8)).resize((GW, GH), Image.BOX)
        f = np.asarray(g, dtype=float) / 255.0
        ratio = (x1 - x0) / (y1 - y0)
        best: Dict[str, float] = {}
        for d, lst in tpls.items():
            for t, r in lst:
                if abs(ratio - r) <= MAX_ASPECT_DIFF:
                    best[d] = min(best.get(d, 9.0), float(np.abs(f - t).mean()))
        ds = sorted((v, d) for d, v in best.items())
        if not ds:
            rd.glyphs.append(Glyph(None, 9.0, 1.0, 0.0, ratio, f))
            ok = False
            continue
        margin = (ds[1][0] / ds[0][0]) if len(ds) > 1 and ds[0][0] > 1e-9 else 9.0
        good = ds[0][0] <= MAX_DIST and margin >= MARGIN
        rd.glyphs.append(Glyph(ds[0][1] if good else None, ds[0][0], margin, _glyph_conf(ds[0][0], margin) if good else 0.0, ratio, f))
        ok = ok and good
    if ok:
        rd.value = int("".join(g.digit for g in rd.glyphs))
        rd.conf = min(g.conf for g in rd.glyphs)
    return rd


def read_digits(mask: np.ndarray, glyph_h: Optional[float] = None) -> Optional[int]:
    return read_shape(mask, glyph_h).value


def read_digits_rgb(crop: Image.Image, on: Callable[[np.ndarray], np.ndarray], glyph_h: Optional[float] = None) -> Optional[int]:
    return read_shape_rgb(crop, on, glyph_h).value


def read_shape_rgb(crop: Image.Image, on: Callable[[np.ndarray], np.ndarray], glyph_h: Optional[float] = None) -> Shape:
    a = np.asarray(crop.convert("RGB")).astype(np.int16)
    return read_shape(on(a), glyph_h)


def decide(ocr_text: Optional[str], ocr_value: Optional[int], shape: Shape, allow_zero: bool = False) -> Tuple[Optional[int], str]:
    """OCR 결과와 글자 모양 결과 중 믿을 값 하나 (없으면 None → 호출한 쪽이 기존 입력값을 그대로 둔다) 와 그 근거 글."""
    clean = bool(re.fullmatch(r"\d{1,7}", (ocr_text or "").strip()))
    oc = (OCR_CLEAN_CONF if clean else OCR_NOISY_CONF) if ocr_value is not None else 0.0
    sc = shape.conf if shape.value is not None else 0.0
    log = f"OCR 원문 {ocr_text!r} → {ocr_value if ocr_value is not None else '읽지 못함'} (신뢰 {oc:.2f}) | 글자 모양 {shape.describe()} | 판정: "
    if ocr_value is None and shape.value is None:
        return None, log + "둘 다 읽지 못함 → 기존 값 유지"
    if shape.value is None:
        if ocr_value == 0 and not allow_zero:
            return None, log + "OCR 만 0 으로 읽음 (믿지 않음) → 기존 값 유지"
        return ocr_value, log + "OCR 값 사용 (글자 모양은 읽지 못함)"
    if ocr_value is None:
        return shape.value, log + "OCR 이 못 읽어 글자 모양 값 사용"
    if ocr_value == shape.value:
        return ocr_value, log + "둘이 같음"
    if sc - oc >= CONF_GAP:
        return shape.value, log + "다르게 읽힘 → 글자 모양 신뢰도가 충분히 높아 사용"
    if oc - sc >= CONF_GAP:
        return ocr_value, log + "다르게 읽힘 → OCR 신뢰도가 충분히 높아 사용"
    return None, log + "다르게 읽혔고 신뢰도 차이가 작음 → 기존 값 유지"


def learn(shape: Shape, ocr_text: Optional[str]) -> None:
    """OCR 이 숫자만 돌려줬고 글자 수가 같으며 읽힌 글자들이 OCR 과 일치할 때, 못 읽은 글자 모양을 그 숫자의 견본 후보로 모아 둔다.
    같은 숫자 후보가 서로 닮은 채 두 번 모이면 견본으로 배운다."""
    t = (ocr_text or "").strip()
    if not re.fullmatch(r"\d{1,7}", t) or len(t) != len(shape.glyphs):
        return
    if any(g.digit is not None and g.digit != c for g, c in zip(shape.glyphs, t)):
        return
    changed = False
    for g, c in zip(shape.glyphs, t):
        if g.digit is not None or g.grid is None or g.dist < 0:
            continue
        lst = _pending.setdefault(c, [])
        mine = _grid_str(g.grid)
        for e in lst:
            if float(np.abs(_g2a(e["g"]) - g.grid - 0.05).mean()) <= 0.12 and abs(e["r"] - g.ratio) <= MAX_ASPECT_DIFF:
                _learned.setdefault(c, []).append((g.grid + 0.05, g.ratio))
                lst.clear()
                changed = True
                break
        else:
            lst.append({"g": mine, "r": round(g.ratio, 3)})
            del lst[:-3]
            changed = True
    if changed:
        _persist()
