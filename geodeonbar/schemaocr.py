"""고난 선택 화면에서 카드 수치를 읽는다 (글자 인식 결과를 해석하는 부분).

글자를 알아보는 건 Windows 내장 OCR 이 하고, 여기서는 (1) 카드마다 읽을 자리를 잘라내고
(2) 읽힌 글자에서 '공격 레벨 +2' 같은 값을 뽑아낸다.
해석 규칙은 namelessslime 님의 '거울던전 제약 비교'(Schema_Calculator) 것을 옮겼다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

from PIL import Image, ImageOps

# ---- 화면 자리 (게임 화면 높이 995 기준, 가로는 화면 가운데 기준) ----
REF_H = 995.0
REF_CX = 853.5
CARD_W = 331.5
CARD_GAP = 21.0
# 카드 왼쪽을 기준으로 한 자리 (x1, x2, y1, y2)
BADGE = (8, 86, 608, 641)  # '적 레벨 증가' 아래의 +N 숫자만 (위의 글자 줄은 뺀다)
BODY = (40, 292, 657, 721)  # '추가되는 고난' 본문 (최대 2줄)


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
    raw_body: str = ""
    raw_badge: str = ""

    def any(self) -> bool:
        return any((self.Ak, self.Df, self.hp, self.tk, self.dm))


def parse_body(raw: str) -> dict:
    t = re.sub(r"\s+", "", str(raw))
    tk = grab(t, "받는피해량감소")
    if not tk:
        tk = 0 - grab_signed(t, "받는피해량")  # '받는 피해량 -25%' -> 받는 피해량 감소 25
    return {
        "Ak": grab(t, "공격레[벨펠뻘]"),
        "Df": grab(t, "방어레[벨펠뻘]"),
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


def read_cards(img: Image.Image, n: int, recognize: Callable[[Image.Image], str]) -> List[ReadCard]:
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
        for inv in (False, True):
            badge_txt = recognize(prep(img, box(BADGE), 4, inv))
            if parse_badge(badge_txt):
                break
        for inv in (False, True):
            body_txt = recognize(prep(img, box(BODY), 3, inv))
            p = parse_body(body_txt)
            if any(p.values()):
                break
        for k, v in p.items():
            setattr(rc, k, v)
        rc.L = parse_badge(badge_txt)
        rc.raw_body, rc.raw_badge = body_txt, badge_txt
        out.append(rc)
    return out


def warnings(r: ReadCard) -> List[str]:
    w = []
    if not r.L:
        w.append("적 레벨 증가를 못 읽었어요")
    if not r.any():
        w.append("본문을 못 읽었어요")
    if r.L > 10 or r.Ak > 15 or r.Df > 15 or r.hp > 100 or abs(r.tk) > 100 or abs(r.dm) > 100:
        w.append("수치가 너무 커요")
    return w
