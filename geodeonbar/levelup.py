"""인격 레벨링 계산기: 현재 레벨 → 목표 레벨에 필요한 경험치와, 보유 인격 학습 티켓으로 채우는 최적 조합.

경험치 표는 명세 그대로다 (30·35·40·45레벨에서 값이 줄어드는 것도 데이터 특성이라 고치지 않는다).
티켓 경험치(50/200/1000/3000)는 실제 게임 값과 대조가 필요하다 - TICKETS 만 고치면 계산은 그대로 따라간다.

최적화는 모두 '정확한 해'이다 (휴리스틱 없음):
- 경험치를 티켓 경험치의 최대공약수(50)로 나눠 단위를 줄인다.
- 목표 이상이면서 목표 + (가장 큰 티켓 단위) 미만의 합계만 보면 된다
  (그보다 크면 티켓 한 장을 빼도 목표를 채우므로 최적일 수 없다).
- 경험치 낭비/티켓 수 최소화: 한계 있는 배낭(이진 분할) 동적 계획법. 보유량이 수만 장이어도 장수가 아니라 log 만큼만 돈다.
- 고등급 보존: 높은 등급부터 '꼭 필요한 최소 장수'를 닫힌 식으로 정한다 (사전식 최소화).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import gcd
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

EXP_PER_LEVEL: Dict[int, int] = {
    1: 10, 2: 12, 3: 15, 4: 20, 5: 27, 6: 40, 7: 59, 8: 88, 9: 125, 10: 168, 11: 227, 12: 298, 13: 381, 14: 482,
    15: 591, 16: 728, 17: 885, 18: 1064, 19: 1261, 20: 1488, 21: 1739, 22: 2016, 23: 2327, 24: 2674, 25: 3047,
    26: 3456, 27: 3899, 28: 4378, 29: 4899, 30: 3899, 31: 4378, 32: 4899, 33: 5468, 34: 6075, 35: 4899, 36: 5468,
    37: 6075, 38: 6722, 39: 7413, 40: 6075, 41: 6722, 42: 7413, 43: 8156, 44: 8953, 45: 7413, 46: 7413, 47: 7413,
    48: 7413, 49: 7413, 50: 8156, 51: 8156, 52: 8156, 53: 8156, 54: 8156, 55: 8953, 56: 8953, 57: 8953, 58: 8953,
    59: 8953, 60: 9792, 61: 9792, 62: 9792, 63: 9792, 64: 9792,
}
MAX_LEVEL = 65

# (등급, 경험치). 새 등급은 여기에 한 줄 더하면 된다.
TICKETS: List[Tuple[str, int]] = [("I", 50), ("II", 200), ("III", 1000), ("IV", 3000)]

MODES = (("waste", "경험치 낭비 최소화"), ("count", "사용 티켓 수 최소화"), ("keep", "고등급 티켓 보존"))


class InputError(ValueError):
    pass


def required_exp(current_level: int, target_level: int, current_exp: int = 0, table: Dict[int, int] = EXP_PER_LEVEL,
                 max_level: int = MAX_LEVEL) -> int:
    ints = all(isinstance(v, int) and not isinstance(v, bool) for v in (current_level, target_level, current_exp))
    if not ints or current_level < 1 or target_level > max_level or current_level > target_level or current_exp < 0:
        raise InputError("잘못된 입력값입니다.")
    if current_level == max_level:
        if current_exp != 0:
            raise InputError("최대 레벨입니다.")
        return 0
    if current_exp >= table[current_level]:
        raise InputError("현재 경험치 범위를 초과했습니다.")
    if current_level == target_level:
        return 0
    return max(0, sum(table[lv] for lv in range(current_level, target_level)) - current_exp)


@dataclass
class SingleTier:
    tier: str
    exp: int
    count: int
    excess: int


def single_tier_counts(need: int, tickets: Sequence[Tuple[str, int]] = TICKETS) -> List[SingleTier]:
    return [SingleTier(n, e, -(-need // e), -(-need // e) * e - need) for n, e in tickets]


@dataclass
class Combo:
    use: List[int]  # tickets 순서대로 사용 장수
    left: List[int]
    gained: int
    excess: int
    shortage: int
    total_used: int
    owned_exp: int
    ok: bool
    need: int
    optimal: bool = True  # 이 구현은 항상 정확한 해다 (참)


def _result(use, owned, exps, need) -> Combo:
    gained = sum(c * e for c, e in zip(use, exps))
    return Combo(list(use), [o - c for o, c in zip(owned, use)], gained, max(0, gained - need), max(0, need - gained),
                 sum(use), sum(o * e for o, e in zip(owned, exps)), gained >= need, need)


def _dp_pick(vals: List[int], owned: List[int], lo: int, hi: int, mode: str) -> Optional[List[int]]:
    """합계가 [lo, hi] 안인 조합 중 mode 기준 최선. 한계 있는 배낭 DP (이진 분할)."""
    INF = 1 << 40
    dp = np.full(hi + 1, INF, dtype=np.int64)
    dp[0] = 0
    chunks = []  # (품목, 묶음 크기 m, 묶음 이전 dp, 이 묶음을 쓴 칸)
    for i, (v, b) in enumerate(zip(vals, owned)):
        left, m = b, 1
        while left > 0:
            k = min(m, left)
            left -= k
            s = k * v
            if s <= hi:
                old = dp
                new = old.copy()
                cand = old[: hi + 1 - s] + k
                take = cand < new[s:]
                new[s:] = np.where(take, cand, new[s:])
                took = np.zeros(hi + 1, dtype=bool)
                took[s:] = take
                chunks.append((i, k, took))
                dp = new
            m *= 2
    window = dp[lo : hi + 1]
    if window.min() >= INF:
        return None
    if mode == "waste":  # 가장 작은 합계, 그 합계에서 최소 장수
        t = lo + int(np.argmax(window < INF))
    else:  # 최소 장수, 같으면 더 작은 합계
        t = lo + int(np.argmin(window))
    use = [0] * len(vals)
    for i, k, took in reversed(chunks):
        if took[t]:
            use[i] += k
            t -= k * vals[i]
    return use


def _keep_high(vals: List[int], owned: List[int], need_u: int) -> Optional[List[int]]:
    """높은 등급부터 꼭 필요한 최소 장수 (사전식 최소화). 부족하면 None."""
    n = len(vals)
    below = [0] * n  # 더 낮은 등급을 전부 썼을 때 낼 수 있는 합계
    acc = 0
    for i in range(n):
        below[i] = acc
        acc += vals[i] * owned[i]
    if acc < need_u:
        return None
    use = [0] * n
    rem = need_u
    for i in range(n - 1, -1, -1):
        c = max(0, -(-(rem - below[i]) // vals[i]))
        use[i] = c
        rem -= c * vals[i]
    return use


def best_combo(need: int, owned: Sequence[int], mode: str = "waste", tickets: Sequence[Tuple[str, int]] = TICKETS) -> Combo:
    """등급이 낮은 순으로 나열된 tickets 와 owned 에 대해 목표 경험치 need 를 채우는 최적 조합."""
    if mode not in {m for m, _ in MODES}:
        raise InputError("알 수 없는 모드입니다.")
    exps = [e for _, e in tickets]
    owned = [max(0, int(o)) for o in owned]
    if len(owned) != len(exps) or need < 0:
        raise InputError("잘못된 입력값입니다.")
    order = sorted(range(len(exps)), key=lambda i: exps[i])  # 경험치 낮은 순
    ex = [exps[i] for i in order]
    ow = [owned[i] for i in order]
    g = 0
    for e in ex:
        g = gcd(g, e)
    vals = [e // g for e in ex]
    need_u = -(-need // g)
    if need == 0:
        use_s = [0] * len(ex)
    else:
        use_s = None
        if mode == "keep":
            use_s = _keep_high(vals, ow, need_u)
        else:
            hi = min(need_u + max(vals) - 1, sum(v * o for v, o in zip(vals, ow)))
            if hi >= need_u:
                use_s = _dp_pick(vals, ow, need_u, hi, mode)
        if use_s is None:  # 부족: 가진 걸 모두 쓴다
            use_s = list(ow)
    use = [0] * len(exps)
    for pos, i in enumerate(order):
        use[i] = use_s[pos]
    return _result(use, owned, exps, need)


def total_exp_label(n: int) -> str:
    return f"{n:,}"


def apply_exp(level: int, exp: int, gained: int, table: Dict[int, int] = EXP_PER_LEVEL, max_level: int = MAX_LEVEL) -> Tuple[int, int]:
    """경험치를 gained 만큼 얻은 뒤의 (레벨, 그 레벨 경험치). 남는 경험치는 다음 레벨로 이월되고 (한 번에 여러 레벨도 오른다),
    최대 레벨에서는 경험치가 0 이 된다."""
    total = max(0, exp) + max(0, gained)
    while level < max_level and total >= table[level]:
        total -= table[level]
        level += 1
    return level, (0 if level >= max_level else total)
