"""고난(제약) 카드 비교 계산. 계산 방식은 namelessslime 님의 '거울던전 제약 비교'(Schema_Calculator)를 옮긴 것입니다.
원본: https://namelessslime.github.io/Schema_Calculator/ (제작자 허락을 받아 사용)

- 필요 피해량 증가: 이 고난 때문에 적을 잡으려면 내 피해량이 얼마나 더 필요한지 (작을수록 좋다)
- 받는 피해: 이 고난 때문에 내가 받는 피해가 얼마나 늘어나는지
- 저항, 치명타 등 다른 보정과 기본·최종 위력 증가는 계산에 넣지 않는다.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

SOURCE_URL = "https://namelessslime.github.io/Schema_Calculator/"
FIELDS = ("L", "Ak", "Df", "hp", "tk", "dm")


def mod(d: float) -> float:
    """레벨 차이 보정: 차이 ÷ (|차이| + 25), 소수 둘째 자리 버림."""
    r = d / (abs(d) + 25.0)
    return math.trunc(r * 100 + (1e-9 if r >= 0 else -1e-9)) / 100


def fl(m: float) -> float:
    return max(1 + m, 0.05)


@dataclass
class Card:
    n: str = ""
    L: float = 0  # 적 레벨 증가 (공격·방어 레벨을 함께 올린다)
    Ak: float = 0  # 적 공격 레벨 추가
    Df: float = 0  # 적 방어 레벨 추가
    hp: float = 0  # 적 최대 체력 증가 %
    tk: float = 0  # 적이 받는 피해량 감소 %
    dm: float = 0  # 적이 가하는 피해량 증가 %

    @property
    def filled(self) -> bool:
        return any(getattr(self, k) for k in FIELDS)


def calc_one(cd: Card, a: float, ed: float, eo: float, md: float) -> Dict[str, float]:
    """a = 내 공격 레벨, md = 내 방어 레벨, ed = 적 방어 레벨, eo = 적 공격 레벨."""
    m0 = mod(a - ed)
    t0 = mod(eo - md)
    m1 = mod(a - ed - cd.L - cd.Df)
    t1 = mod(eo + cd.L + cd.Ak - md)
    return {
        "deal": ((1 + cd.hp / 100) * fl(m0) / fl(m1) / max(1 - cd.tk / 100, 0.05) - 1) * 100,
        "take": (fl(t1) / fl(t0) * max(1 + (cd.dm or 0) / 100, 0) - 1) * 100,
    }


def merge(cards: List[Card]) -> Card:
    m = Card(" + ".join(c.n for c in cards))
    for c in cards:
        for k in FIELDS:
            setattr(m, k, getattr(m, k) + (getattr(c, k) or 0))
    return m


# ---- 모드: (키, 이름, 카드 수, 하드 여부, [(층 키, 층 이름), ...]) ----
@dataclass(frozen=True)
class Mode:
    key: str
    name: str
    hard: bool
    pages: List[tuple]  # [(page_key, label, n_cards)]


MODES = [
    Mode("pre", "제약 계산기", False, [("normal", "노멀", 3), ("hard", "하드", 4)]),
    Mode("main", "노멀 구멍런", False, [(f"f{i}", f"{i}층", 3) for i in range(1, 5)]),
    Mode("hard", "하드 쌍구멍", True, [(f"h{i}", f"{i}층", 4) for i in range(1, 5)]),
]


def is_hard_page(key: str) -> bool:
    return key == "hard" or (len(key) == 2 and key[0] == "h" and key[1].isdigit())


def pref(card: "Card") -> int:
    """딜 손실이 같을 때의 우선순위: 공격 레벨 > 최종 위력 > 기본 위력 (카드 이름으로 구분한다)."""
    n = (card.n or "").replace(" ", "")
    if "기본위력" in n:
        return 1
    if "최종위력" in n:
        return 2
    return 3


def rank(cards: List[Card], a, ed, eo, md, hard: bool):
    """채워진 카드 중 딜 손실이 가장 작은 카드의 번호(best)와, 하드면 두 번째(second). 없으면 -1."""
    rs = [calc_one(c, a, ed, eo, md) for c in cards]
    idx = [i for i, c in enumerate(cards) if c.filled]
    best = min(idx, key=lambda i: (round(rs[i]["deal"], 9), -pref(cards[i]), i), default=-1)
    second = -1
    if hard:
        rest = [i for i in idx if i != best]
        second = min(rest, key=lambda i: (round(rs[i]["deal"], 9), -pref(cards[i]), i), default=-1)
    return rs, best, second


def best_take(cards: List[Card], rs) -> int:
    idx = [i for i, c in enumerate(cards) if c.filled]
    return min(idx, key=lambda i: (rs[i]["take"], i), default=-1)


def cumulative(mode: Mode, store: Dict[str, List[Card]], a, ed, eo, md):
    """층을 지날 때마다 '딜 손실 최소(하드는 상위 2개)' 카드를 계속 더해 가는 누적 필요 피해량 증가.
    [(층 이름, 이 층에서 늘어난 양, 여기까지 합계, [고른 카드 이름...]), ...]"""
    if mode.key == "pre":
        return []
    run: List[Card] = []
    prev = 0.0
    segs = []
    for key, label, _n in mode.pages:
        cards = store.get(key, [])
        _rs, b, b2 = rank(cards, a, ed, eo, md, is_hard_page(key))
        picks = [cards[i] for i in (b, b2) if i >= 0]
        if not picks:
            continue
        run += picks
        t = calc_one(merge(run), a, ed, eo, md)["deal"]
        segs.append((label, max(0.0, t - prev), t, [c.n for c in picks]))
        prev = t
    return segs


# ---- 저장 ----
@dataclass
class SchemaState:
    mode: str = "main"
    page: Dict[str, str] = field(default_factory=dict)  # 모드별로 보던 층
    levels: Dict[str, List[float]] = field(default_factory=dict)  # 모드별 [내 공격, 내 방어, 적 공격, 적 방어]
    store: Dict[str, Dict[str, List[Card]]] = field(default_factory=dict)

    def mode_obj(self) -> Mode:
        return next((m for m in MODES if m.key == self.mode), MODES[1])

    def cards(self, mode_key: Optional[str] = None, page: Optional[str] = None) -> List[Card]:
        m = next((x for x in MODES if x.key == (mode_key or self.mode)), MODES[1])
        pages = {k: n for k, _l, n in m.pages}
        page = page or self.page.get(m.key) or m.pages[0][0]
        if page not in pages:
            page = m.pages[0][0]
        st = self.store.setdefault(m.key, {})
        lst = st.setdefault(page, [])
        while len(lst) < pages[page]:
            lst.append(Card(f"제약 {len(lst) + 1}"))
        return lst

    def lv(self, mode_key: Optional[str] = None) -> List[float]:
        return self.levels.setdefault(mode_key or self.mode, [65, 65, 65, 65])


def _num(v, lo=-1000.0, hi=1000.0) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return 0.0
    if x != x or x in (float("inf"), float("-inf")):
        return 0.0
    return min(max(x, lo), hi)


def load(path) -> SchemaState:
    st = SchemaState()
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if raw.get("mode") in {m.key for m in MODES}:
            st.mode = raw["mode"]
        for m in MODES:
            ok = {k for k, _l, _n in m.pages}
            pg = raw.get("page", {}).get(m.key)
            if pg in ok:
                st.page[m.key] = pg
            lv = raw.get("levels", {}).get(m.key)
            if isinstance(lv, list) and len(lv) == 4:
                st.levels[m.key] = [_num(x, 0, 999) for x in lv]
            for k, lst in (raw.get("store", {}).get(m.key) or {}).items():
                if k not in ok or not isinstance(lst, list):
                    continue
                cards = []
                for d in lst[:6]:
                    if not isinstance(d, dict):
                        continue
                    c = Card(str(d.get("n", ""))[:24])
                    for f in FIELDS:
                        setattr(c, f, _num(d.get(f, 0)))
                    cards.append(c)
                st.store.setdefault(m.key, {})[k] = cards
    except (OSError, ValueError, AttributeError, TypeError):
        return SchemaState()
    return st


def save(path, st: SchemaState) -> None:
    data = {
        "v": 1,
        "mode": st.mode,
        "page": st.page,
        "levels": st.levels,
        "store": {mk: {pk: [asdict(c) for c in lst] for pk, lst in pages.items()} for mk, pages in st.store.items()},
    }
    try:
        p = Path(path)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass
