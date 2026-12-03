"""층마다 나올 수 있는 고난 목록 (나무위키 '거울 던전 8' 고난 표 기준).

표의 '2층' 목록이 게임의 1번째 고난 선택 화면이다. (한 층 앞서 표기) 그래서 선택 화면 층 N 은 표의 N+1 층 목록을 쓴다.
계산에 쓰는 값만 담았다: Ak 공격 레벨, Df 방어 레벨, hp 최대 체력 %, tk 받는 피해량 감소 %, dm 가하는 피해량 %.
기본 위력 +1 과 최종 위력 +1 은 공격 레벨 +3 으로 쳐서 Ak 에 더했다. (수비 스킬·합 위력·파괴력은 계산에 안 넣으므로 0 이다.)
표의 이름 오타는 실제 게임 화면 이름으로 고쳤다 (3층 '강인함 IV' -> III, 4층 '예리 IV' -> III).
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

# 표 층 -> [(이름, Ak, Df, hp, tk, dm)]
_RAW: Dict[int, List[tuple]] = {
    2: [
        ("공격 레벨 강화 I", 1, 0, 0, 0, 0),
        ("방어 레벨 강화", 0, 2, 0, 0, 0),
        ("강인함 I", 0, 1, 2.5, 0, 0),
        ("성장 I", 0, 0, 5, 0, 0),
        ("수비 스킬 강화", 0, 0, 0, 0, 0),
        ("받는 피해량 감소 강화", 0, 0, 0, 5, 0),
    ],
    3: [
        ("공격 레벨 강화 II", 2, 0, 0, 0, 0),
        ("육체 강화 I", 1, 1, 2.5, 0, 0),
        ("예리 I", 1, 0, 5, 0, 0),
        ("강인함 II", 0, 1, 7.5, 0, 0),
        ("강인함 III", 0, 2, 5, 0, 0),
        ("성장 II", 0, 0, 10, 0, 0),
        ("완강함 I", 0, 0, 0, 7.5, 7.5),
    ],
    4: [
        ("예리 II", 2, 0, 7.5, 0, 0),
        ("예리 III", 3, 0, 5, 0, 0),
        ("강인함 IV", 0, 3, 7.5, 0, 0),
        ("강인함 V", 0, 4, 5, 0, 0),
        ("성장 III", 0, 0, 15, 0, 0),
        ("합 위력 증폭", 0, 0, 7.5, 0, 0),
        ("최종 위력 증폭", 3, 0, 5, 0, 0),
        ("기본 위력 증폭", 3, 0, 2.5, 0, 0),
    ],
    5: [
        ("예리 IV", 3, 0, 15, 0, 0),
        ("육체 강화 II", 2, 3, 10, 0, 0),
        ("육체 강화 III", 3, 2, 10, 0, 0),
        ("성장 IV", 0, 0, 30, 0, 0),
        ("합 위력 증강", 0, 0, 15, 0, 0),
        ("최종 위력 증강", 3, 0, 12.5, 0, 0),
        ("기본 위력 증강", 3, 0, 10, 0, 0),
        ("파괴력", 0, 0, 0, 0, 0),
        ("완강함 II", 0, 0, 0, 25, 25),
    ],
}

# 평행중첩 모드(6~10층)와 EXTREME(11~15층) 목록. 가하는 피해량(dm)은 EXTREME 의 '피해량 증가' 도 같은 칸에 담았고,
# 보스 전투 최대 체력은 뺐다. (지금 계산기 화면은 1~4층만 있어서 이 층들은 아직 화면에서 쓰지 않는다)
_RAW.update({
    6: [
        ('예리 V', 4, 0, 10, 0, 5),
        ('육체 강화 IV', 3, 3, 7.5, 0, 5),
        ('육체 강화 V', 4, 2, 5, 0, 5),
        ('성장 V', 1, 0, 25, 0, 5),
        ('합 위력 증강 II', 1, 0, 10, 0, 5),
        ('최종 위력 증강 II', 4, 0, 7.5, 0, 5),
        ('기본 위력 증강 II', 4, 0, 5, 0, 5),
        ('파괴력 II', 0, 0, 0, 0, 5),
    ],
    7: [
        ('예리 VI', 5, 0, 10, 0, 5),
        ('강인함 VI', 2, 6, 10, 0, 5),
        ('육체 강화 VI', 5, 2, 5, 0, 5),
        ('성장 VI', 2, 0, 25, 0, 5),
        ('합 위력 증강 IV', 2, 0, 10, 0, 5),
        ('최종 위력 증강 IV', 5, 0, 7.5, 0, 5),
        ('기본 위력 증강 IV', 5, 0, 5, 0, 5),
        ('파괴력 IV', 0, 0, 0, 0, 5),
    ],
    8: [
        ('예리 VII', 5, 0, 20, 0, 7.5),
        ('강인함 VII', 2, 6, 20, 0, 7.5),
        ('육체 강화 VII', 5, 2, 15, 0, 7.5),
        ('성장 VII', 2, 0, 35, 0, 7.5),
        ('합 위력 증강 IV', 2, 0, 20, 0, 7.5),
        ('최종 위력 증강 IV', 5, 0, 17.5, 0, 7.5),
        ('기본 위력 증강 IV', 5, 0, 15, 0, 7.5),
        ('파괴력 IV', 0, 0, 0, 0, 7.5),
    ],
    9: [
        ('예리 VIII', 6, 0, 30, 0, 5),
        ('강인함 VIII', 3, 6, 30, 0, 7.5),
        ('육체 강화 VIII', 5, 4, 22.5, 0, 7.5),
        ('성장 VIII', 3, 0, 45, 0, 7.5),
        ('합 위력 증강 V', 1, 0, 25, 0, 7.5),
        ('최종 위력 증강 V', 7, 0, 20, 0, 7.5),
        ('기본 위력 증강 V', 7, 0, 15, 0, 7.5),
        ('파괴력 V', 0, 0, 0, 0, 7.5),
    ],
    10: [
        ('예리 IX', 8, 0, 40, 0, 10),
        ('강인함 IX', 3, 9, 40, 0, 10),
        ('육체 강화 IX', 6, 5, 32.5, 0, 10),
        ('성장 IX', 3, 0, 72.5, 0, 10),
        ('합 위력 증강 VI', 2, 0, 40, 0, 10),
        ('최종 위력 증강 VI', 8, 0, 35, 0, 10),
        ('기본 위력 증강 VI', 8, 0, 30, 0, 10),
        ('파괴력 VI', 0, 0, 0, 0, 10),
    ],
    11: [
        ('예리 XII', 8, 3, 40, 0, 10),
        ('강인함 XII', 4, 11, 40, 0, 10),
        ('육체 강화 XII', 6, 7, 35, 0, 10),
        ('성장 XII', 3, 3, 72.5, 0, 10),
        ('합 위력 증강 VII', 2, 2, 42.5, 0, 10),
        ('최종 위력 증강 VII', 8, 2, 37.5, 0, 10),
        ('기본 위력 증강 VII', 8, 2, 32.5, 0, 10),
    ],
    12: [
        ('예리 XIII', 8, 5, 40, 0, 12.5),
        ('강인함 XIII', 5, 12, 42.5, 0, 10),
        ('육체 강화 XIII', 7, 7, 40, 0, 10),
        ('성장 XIII', 3, 3, 80, 0, 10),
        ('합 위력 증강 VIII', 3, 3, 45, 0, 12.5),
        ('최종 위력 증강 VIII', 8, 2, 40, 0, 12.5),
        ('기본 위력 증강 VIII', 8, 2, 35, 0, 12.5),
    ],
    13: [
        ('예리 XIV', 10, 5, 40, 0, 15),
        ('강인함 XIV', 5, 15, 45, 0, 10),
        ('육체 강화 XIV', 8, 8, 45, 0, 10),
        ('성장 XIV', 3, 3, 90, 0, 10),
        ('합 위력 증강 IX', 4, 4, 45, 0, 15),
        ('최종 위력 증강 IX', 9, 3, 40, 0, 15),
        ('기본 위력 증강 IX', 9, 3, 35, 0, 15),
    ],
    14: [
        ('예리 XV', 10, 5, 40, 0, 15),
        ('강인함 XV', 5, 15, 45, 0, 10),
        ('육체 강화 XV', 8, 8, 45, 0, 10),
        ('성장 XV', 3, 3, 90, 0, 10),
        ('합 위력 증강 X', 4, 4, 45, 0, 15),
        ('최종 위력 증강 X', 9, 3, 40, 0, 15),
        ('기본 위력 증강 X', 9, 3, 35, 0, 15),
    ],
    15: [
        ('예리 XVI', 10, 5, 40, 0, 15),
        ('강인함 XVI', 5, 15, 45, 0, 10),
        ('육체 강화 XVI', 8, 8, 45, 0, 10),
        ('성장 XVI', 3, 3, 90, 0, 10),
        ('합 위력 증강 XI', 4, 4, 45, 0, 15),
        ('최종 위력 증강 XI', 9, 3, 40, 0, 15),
        ('기본 위력 증강 XI', 9, 3, 35, 0, 15),
    ],
})

POOL: Dict[int, List[dict]] = {
    f: [dict(name=r[0], Ak=r[1], Df=r[2], hp=r[3], tk=r[4], dm=r[5]) for r in rows] for f, rows in _RAW.items()
}
KEYS = ("Ak", "Df", "hp", "tk", "dm")


def table_floor(page_key: str) -> Optional[int]:
    """고난 선택 화면의 층 키('f1', 'h3' …)를 표의 층으로 바꾼다. 층을 모르는 화면('normal', 'hard')은 None."""
    if len(page_key) == 2 and page_key[0] in "fh" and page_key[1].isdigit():
        f = int(page_key[1]) + 1
        return f if f in POOL else None
    return None


def snap(parsed: dict, floor: Optional[int]) -> Tuple[Optional[dict], bool]:
    """읽은 값을 그 층에 실제로 나올 수 있는 고난 중 가장 가까운 것으로 맞춘다.
    (고난, 읽은 값과 정확히 같았는지). 비슷한 후보가 둘이거나 너무 다르면 (None, False)."""
    pool = POOL.get(floor or 0)
    if not pool:
        return None, False

    def dist(e):
        # 공격/방어 레벨은 글자가 또렷해서 틀리면 다른 고난이다 (라벨을 못 읽어 0 이 된 걸 '고친' 값으로 착각하지 않도록 정확히 같아야 한다).
        # 퍼센트 칸(체력·받는/가하는 피해량)만 한두 단계 오차를 봐준다.
        if abs(float(parsed.get("Ak", 0)) - e["Ak"]) or abs(float(parsed.get("Df", 0)) - e["Df"]):
            return 99.0
        return sum(abs(float(parsed.get(k, 0)) - e[k]) / 2.5 for k in ("hp", "tk", "dm"))

    ds = sorted((dist(e), i) for i, e in enumerate(pool))
    best, second = ds[0], ds[1] if len(ds) > 1 else (99, 0)
    if best[0] == 0:
        return pool[best[1]], True
    if best[0] <= 2.0 and second[0] - best[0] >= 1.0:
        return pool[best[1]], False
    return None, False


# ---------- 이름으로 찾기 ----------
import re as _re

_ROMAN = {"I": 1, "V": 5, "X": 10}


def _norm(s: str) -> str:
    return _re.sub(r"\s+", "", str(s))


def _split_name(name: str):
    """'육체 강화 IV' -> ('육체강화', 4).  숫자(로마자)가 없으면 (이름, None)."""
    n = _norm(name)
    m = _re.fullmatch(r"(.*?)([IVX]+)", n)
    if not m:
        return n, None
    return m.group(1), _roman(m.group(2))


def _roman(t: str) -> Optional[int]:
    vals = [_ROMAN.get(c) for c in t]
    if not vals or None in vals:
        return None
    tot = 0
    for i, v in enumerate(vals):
        tot += -v if i + 1 < len(vals) and v < vals[i + 1] else v
    return tot if 1 <= tot <= 20 else None


_UNI = {"Ⅰ": "I", "Ⅱ": "II", "Ⅲ": "III", "Ⅳ": "IV", "Ⅴ": "V", "Ⅵ": "VI", "Ⅶ": "VII", "Ⅷ": "VIII", "Ⅸ": "IX", "Ⅹ": "X",
        "Ⅺ": "XI", "Ⅻ": "XII"}


def _read_numeral(after: str) -> Optional[int]:
    """이름 바로 뒤에 붙은 로마자를 읽는다. OCR 이 I 를 l, |, 1, ! 로 읽는 경우를 봐준다."""
    t = "".join(_UNI.get(c, c) for c in after[:6])
    m = _re.match(r"[IVXlLi|!1]+", t)
    if not m:
        return None
    g = _re.sub(r"[lLi|!1]", "I", m.group(0).replace("v", "V").replace("x", "X"))
    return _roman(g)


def _bases():
    out = {}
    for f, rows in POOL.items():
        for e in rows:
            b, num = _split_name(e["name"])
            out.setdefault(b, []).append((f, e, num))
    return out


_BASES = _bases()


def identify(text: str, parsed: dict, floor: Optional[int]):
    """카드 아래 칸에서 읽은 글자(이름+효과)로 고난을 찾는다.
    이름이 읽히면 같은 이름(들) 중에서 읽은 숫자와 가장 잘 맞는 것을 고른다. 숫자 일부를 못 읽어도(0) 이름이 맞으면 찾는다.
    층을 알면 그 층 목록에서만, 모르면(None) 모든 층에서 찾는다. (고난, 정확히 일치했는지) 못 찾으면 (None, False)."""
    t = _norm(text)
    found = None
    for b in sorted(_BASES, key=len, reverse=True):
        i = t.find(b)
        if i >= 0 and len(b) >= 3:
            found = (b, _read_numeral(t[i + len(b):]))
            break
    if found is None:
        return None, False
    base, num = found
    cands = [(f, e, n) for f, e, n in _BASES[base] if floor is None or f == floor]
    if not cands:
        return None, False

    def score(e, n):
        sc = 0.0
        for k in KEYS:
            p, v = float(parsed.get(k, 0)), e[k]
            if p == v:
                continue
            if p == 0:
                sc += 0.4  # 읽다가 놓친 값
            elif k in ("Ak", "Df") or v == 0:
                sc += 1.5  # 읽은 값이 다르다
            else:
                sc += 0.5 * abs(p - v) / 2.5
        if num is not None and n is not None and num != n:
            sc += 1.0
        return sc

    ranked = sorted(((score(e, n), f, e) for f, e, n in cands), key=lambda x: (x[0], x[1]))
    best = ranked[0]
    if best[0] > 1.6:
        return None, False
    if len(ranked) > 1 and ranked[1][0] - best[0] < 0.45:
        return None, False
    return best[2], best[0] == 0
