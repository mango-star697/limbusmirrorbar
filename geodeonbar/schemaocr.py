"""고난 선택 화면에서 카드 수치를 읽는다 (글자 인식 결과를 해석하는 부분).

글자를 알아보는 건 Windows 내장 OCR 이 하고, 여기서는 (1) 카드마다 읽을 자리를 잘라내고
(2) 읽힌 글자에서 '공격 레벨 +2' 같은 값을 뽑아낸다.
해석 규칙은 namelessslime 님의 '거울던전 제약 비교'(Schema_Calculator) 것을 옮겼다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps

from .schemadata import identify, snap

# ---- 화면 자리 (게임 화면 높이 995 기준, 가로는 화면 가운데 기준) ----
REF_H = 995.0
REF_CX = 853.5
CARD_W = 331.5
CARD_GAP = 21.0
# 카드 왼쪽을 기준으로 한 자리 (x1, x2, y1, y2)
BADGE = (8, 86, 608, 641)  # '적 레벨 증가' 아래의 +N 숫자만 (위의 글자 줄은 뺀다)
# 이름 줄부터 본문 끝까지 한 번에 읽는다 (이름으로 고난을 찾고, 본문 숫자로 확인한다)
PANEL = (40, 325, 614, 742)
BODY = (40, 292, 648, 738)  # '추가되는 고난' 본문 (평행중첩 층은 3줄까지)


def card_lefts(n: int) -> List[float]:
    start = REF_CX - (n * CARD_W + (n - 1) * CARD_GAP) / 2.0
    return [start + i * (CARD_W + CARD_GAP) for i in range(n)]


def prep(img: Image.Image, box, scale: float, invert: bool = False, pad: int = 12) -> Image.Image:
    """잘라서 키우고(스케일), 흑백으로 바꾸고, 가장자리에 여백을 둔다. 밝은 글씨를 어두운 글씨로 뒤집을 수도 있다."""
    c = img.crop(box).convert("L")
    c = c.resize((max(1, round(c.width * scale)), max(1, round(c.height * scale))), Image.LANCZOS)
    c = ImageOps.autocontrast(c, cutoff=1)
    if invert:
        c = ImageOps.invert(c)
    return ImageOps.expand(c, border=pad, fill=255 if invert else 0)


# ---- 글자 -> 값 (원본 해석 규칙) ----
NUM = r"([0-9OolI|]+(?:[.,][0-9OolI|]+)?)"
PCT_MAX = 50.0


def fix_num(s: str) -> float:
    s = re.sub(r"[Oo]", "0", s)
    s = re.sub(r"[lI|]", "1", s)
    s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def grab(t: str, label: str) -> float:
    m = re.search(label + r"[+＋十]?" + NUM, t)
    return fix_num(m.group(1)) if m else 0.0


def grab_signed(t: str, label: str) -> float:
    m = re.search(label + r"([+＋十\-−–—ー]?)" + NUM, t)
    if not m:
        return 0.0
    v = fix_num(m.group(2))
    return -v if re.match(r"[\-−–—ー]", m.group(1) or "") else v


def _grab_not_after(t: str, label: str, banned: str) -> float:
    for m in re.finditer(label + r"[+＋十]?" + NUM, t):
        if t[max(0, m.start() - len(banned)):m.start()] != banned:
            return fix_num(m.group(1))
    return 0.0


def ok_pct(v: float) -> bool:
    return 0 < v <= PCT_MAX and (v * 2) % 5 == 0


def fix_pct(v: float) -> float:
    """'10%' 의 % 가 숫자로 붙어 109, 100 처럼 읽힌 것을 바로잡는다 (게임 수치는 2.5 단위, 최대 50)."""
    a = abs(v)
    sg = -1 if v < 0 else 1
    if not a or ok_pct(a):
        return v
    s = str(int(round(a)))
    cands = []
    if len(s) > 1:
        cands.append(float(s[:-1]))
    if len(s) > 2:
        cands.append(float(s[:-2]))
    cands.append(a / 10)
    for c in cands:
        if ok_pct(c):
            return sg * c
    return v


@dataclass
class ReadCard:
    L: float = 0
    Ak: float = 0
    Df: float = 0
    hp: float = 0
    tk: float = 0
    dm: float = 0
    name: str = ""
    snapped: int = 0  # 0 = 읽은 그대로, 1 = 층 목록과 정확히 일치, 2 = 가장 가까운 고난으로 맞춤
    raw: dict = field(default_factory=dict)  # 맞추기 전에 읽은 값 (층을 바꿔 다시 맞출 때 쓴다)
    raw_body: str = ""
    raw_badge: str = ""

    def any(self) -> bool:
        return any((self.Ak, self.Df, self.hp, self.tk, self.dm))


def parse_body(raw: str) -> dict:
    t = re.sub(r"\s+", "", str(raw))
    tk = grab(t, "받는피해량감소")
    if not tk:
        tk = 0 - grab_signed(t, "받는피해량")  # '받는 피해량 -25%' -> 받는 피해량 감소 25
    # 기본 위력 +1, 최종 위력 +1 은 공격 레벨 +3 으로 친다 ('수비 스킬 최종 위력' 은 다른 효과라 뺀다)
    power = 3 * (grab(t, "기본위력") + _grab_not_after(t, "최종위력", "스킬"))
    return {
        "Ak": grab(t, "공격레[벨펠뻘밀멜]") + power,
        "Df": grab(t, "[방망]어레[벨펠뻘밀멜]"),
        "hp": fix_pct(grab(t, "최대[체세]력")),
        "tk": fix_pct(tk),
        "dm": fix_pct(grab_signed(t, "가하는피해량")),
    }


def parse_badge(raw: str) -> int:
    """'+2' 처럼 읽힌 글자에서 숫자를 뽑는다. 테두리가 '|' 로 읽히는 건 무시하고, + 뒤의 l/I 는 1 로 본다."""
    t = str(raw).replace("|", " ")
    m = re.search(r"\d+", t)
    if m:
        return int(m.group(0))
    # 가는 '1' 은 l, t, I, ! 로 잘 읽히니 + 뒤에 글자 비슷한 게 있으면 1 로 본다
    return 1 if re.search(r"[+＋十]\s*[A-Za-z!ㅣ]", t) else 0


# ---- '적 레벨 증가 +N' 숫자 읽기 ----
# 이 숫자는 노란 글씨라서 노란 픽셀만 뽑으면 글자 인식 없이도 또렷하게 나온다.
# 게임 글꼴의 1 과 2 는 실제 화면에서 따 둔 모양과 비교하고, 그 밖의 숫자는 글자 인식으로 읽는다.
_TPL = {
    "1": ['0001111111', '1111111111', '1111111111', '0000111111', '0000111111', '0000111111', '0000111111', '0000111111', '0000111111', '0000111111', '0000111111', '0000111111', '0000111111', '0000111111'],
    "2": ['0111111110', '1111111111', '1110000111', '1100000111', '0000000111', '0000011111', '0001111110', '1111110000', '1111000000', '1110000000', '1110000000', '1111000000', '1111111111', '1111111111'],
}
_TPL_ARR = {k: np.array([[int(c) for c in row] for row in v]) for k, v in _TPL.items()}


def badge_mask(img: Image.Image) -> np.ndarray:
    a = np.asarray(img.convert("RGB")).astype(int)
    return (a[..., 0] > 170) & (a[..., 1] > 120) & (a[..., 2] < 110)


def _segments(m: np.ndarray):
    cols = np.where(m.any(axis=0))[0]
    if len(cols) == 0:
        return []
    segs, st, pv = [], cols[0], cols[0]
    for c in cols[1:]:
        if c != pv + 1:
            segs.append((st, pv))
            st = c
        pv = c
    segs.append((st, pv))
    return segs


def badge_digit(m: np.ndarray) -> Optional[int]:
    """노란 글씨 마스크에서 '+' 뒤의 숫자 한 자리를 알아본다. 1 또는 2 로 확실할 때만 값을 돌려준다."""
    segs = _segments(m)
    if len(segs) < 2:
        return None
    a, b = segs[-1]
    sub = m[:, a : b + 1]
    rows = np.where(sub.any(axis=1))[0]
    if len(rows) < 6:
        return None
    sub = sub[rows[0] : rows[-1] + 1]
    small = Image.fromarray((sub * 255).astype("uint8")).resize((10, 14), Image.BILINEAR)
    arr = (np.asarray(small) > 100).astype(int)
    dist = {k: float((arr != t).mean()) for k, t in _TPL_ARR.items()}
    best = min(dist, key=dist.get)
    other = max(dist.values())
    if dist[best] < 0.30 and other - dist[best] > 0.15:
        return int(best)
    return None


def read_badge(img: Image.Image, box, recognize: Callable[[Image.Image], str]) -> Tuple[int, str]:
    crop = img.crop(box)
    m = badge_mask(crop)
    d = badge_digit(m)
    if d:
        return d, f"+{d}"
    txt = ""
    if m.sum() >= 20:  # 노란 글씨만 남겨 검은 글씨/흰 바탕으로 크게 키워서 읽는다
        pic = Image.fromarray(np.where(m, 0, 255).astype("uint8")).convert("L")
        pic = pic.resize((pic.width * 6, pic.height * 6), Image.LANCZOS)
        txt = recognize(ImageOps.expand(pic, border=30, fill=255))
        v = parse_badge(txt)
        if v:
            return v, txt
    for inv in (False, True):
        txt = recognize(prep(img, box, 4, inv))
        v = parse_badge(txt)
        if v:
            return v, txt
    return 0, txt


def match_card(text: str, parsed: dict, floor: Optional[int]):
    """(고난, 정확 여부). 이름으로 먼저 찾고, 이름을 못 읽었으면 숫자만으로 층 목록에서 맞춘다."""
    e, exact = identify(text, parsed, floor)
    if e is not None:
        return e, exact
    # 본문을 아예 못 읽은 것(전부 0)을 '효과 없는 고난'으로 착각하지 않도록, 위력/수비/파괴 글자가 보일 때만 맞춘다
    if not any(parsed.values()) and not re.search(r"위력|수비|파괴", text):
        return None, False
    return snap(parsed, floor)


def read_cards(img: Image.Image, n: int, recognize: Callable[[Image.Image], str],
               floor: Optional[int] = None) -> List[ReadCard]:
    """게임 화면 한 장에서 카드 n 장의 수치를 읽는다. recognize(그림) -> 글자."""
    w, h = img.size
    s = h / REF_H
    out: List[ReadCard] = []
    for left in card_lefts(n):
        def box(b):
            x1, x2, y1, y2 = b
            cx = w / 2.0
            return (max(0, round(cx + (left + x1 - REF_CX) * s)), max(0, round(y1 * s)),
                    min(w, round(cx + (left + x2 - REF_CX) * s)), min(h, round(y2 * s)))

        rc = ReadCard()
        badge_txt, body_txt = "", ""
        level, badge_txt = read_badge(img, box(BADGE), recognize)
        found = None
        for src, inv in ((PANEL, False), (PANEL, True), (BODY, False)):
            body_txt = recognize(prep(img, box(src), 3, inv))
            p = parse_body(body_txt)
            found = identify(body_txt, p, floor)[0]
            if found is not None or any(p.values()):
                break
        for k, v in p.items():
            setattr(rc, k, v)
        rc.L = level
        rc.raw = dict(p)
        e, exact = match_card(body_txt, p, floor)
        if e is not None:
            for k in ("Ak", "Df", "hp", "tk", "dm"):
                setattr(rc, k, float(e[k]))
            rc.name, rc.snapped = e["name"], 1 if exact else 2
        rc.raw_body, rc.raw_badge = body_txt, badge_txt
        out.append(rc)
    return out


def refit(rows: List[ReadCard], floor: Optional[int]) -> List[ReadCard]:
    """이미 읽은 카드를 다른 층 목록 기준으로 다시 맞춘다. (글자를 다시 읽지 않는다)"""
    import copy

    out = []
    for r in rows:
        c = copy.copy(r)
        c.name, c.snapped = "", 0
        for k in ("Ak", "Df", "hp", "tk", "dm"):
            setattr(c, k, float(r.raw.get(k, getattr(r, k))))
        e, exact = match_card(r.raw_body, c.raw, floor)
        if e is not None:
            for k in ("Ak", "Df", "hp", "tk", "dm"):
                setattr(c, k, float(e[k]))
            c.name, c.snapped = e["name"], 1 if exact else 2
        out.append(c)
    return out


def _has_badge(img: Image.Image, box) -> bool:
    """이 자리에 노란 '+숫자' 가 있는지 (글자 인식 없이 색과 모양만 본다)."""
    crop = img.crop(box)
    if crop.width < 8 or crop.height < 8:
        return False
    m = badge_mask(crop)
    frac = float(m.mean())
    if not 0.02 <= frac <= 0.14:
        return False
    segs = _segments(m)
    if len(segs) < 2:
        return False
    rows = np.where(m.any(axis=1))[0]
    return (rows[-1] - rows[0] + 1) >= crop.height * 0.30


def detect_card_count(img: Image.Image) -> int:
    """고난 선택 화면인지 보고, 카드가 몇 장인지 돌려준다 (하드 4, 노멀 3, 고난 화면이 아니면 0)."""
    w, h = img.size
    s = h / REF_H
    for n in (4, 3):
        ok = True
        for left in card_lefts(n):
            x1, x2, y1, y2 = BADGE
            cx = w / 2.0
            box = (max(0, round(cx + (left + x1 - REF_CX) * s)), round(y1 * s),
                   min(w, round(cx + (left + x2 - REF_CX) * s)), min(h, round(y2 * s)))
            if not _has_badge(img, box):
                ok = False
                break
        if ok:
            return n
    return 0


def apply_rows(cards, rows) -> List[str]:
    """읽은 카드(rows)를 계산기 카드(cards)에 채운다. 못 읽은 카드는 그대로 두고, 의심스러운 곳은 안내 문구로 돌려준다."""
    notes: List[str] = []
    for i, (cd, r) in enumerate(zip(cards, rows)):
        if not (r.L or r.any() or r.snapped):
            notes.append(f"카드 {i + 1}: 못 읽어서 그대로 뒀어요")
            continue
        for f in ("L", "Ak", "Df", "hp", "tk", "dm"):
            setattr(cd, f, float(getattr(r, f)))
        if r.name:
            cd.n = r.name
        w = warnings(r)
        if w:
            notes.append(f"카드 {i + 1}: " + ", ".join(w))
    return notes


def warnings(r: ReadCard) -> List[str]:
    w = []
    if not r.L:
        w.append("적 레벨 증가를 못 읽었어요")
    if not r.any() and not r.snapped:
        w.append("본문을 못 읽었어요")
    if r.snapped == 2:
        w.append(f"'{r.name}' 로 맞췄어요 (읽은 값과 조금 달라요)")
    if r.L > 10 or r.Ak > 15 or r.Df > 15 or r.hp > 100 or abs(r.tk) > 100 or abs(r.dm) > 100:
        w.append("수치가 너무 커요")
    return w
