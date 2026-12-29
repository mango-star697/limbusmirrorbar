"""정가 계산기: 지금 가진 파편과 선택 상자로 원하는 인격/E.G.O 를 정가하려면 거던을 몇 판 더 돌아야 하는지.

정가 = 자판기에서 특정 수감자의 자아 파편으로 교환. 필요 파편: 3성 인격 400, E.G.O 400, 2성 인격 150.
선택 상자 1개 = 해당 수감자 파편 1~3개 (평균 2개로 가정한 값은 '예상'으로만 표시한다).

가정 (확인 필요):
- 5층 완주 기준 경험치: 노멀 보너스 1판 45, 하드 3회 몰아서 225, 하드 나눠서 75/80/95, 보너스가 끝난 뒤 판당 30. 15층도 같음.
- 패스 10 경험치 = 1레벨, 남는 경험치는 이월.
- 반복 보상 구간: 레벨당 상자 무료 1개 / 유료 3개 (그 앞 구간의 보상표는 없어서 이 계산은 반복 구간 기준).
- 하드 '몰아서'는 남은 보너스가 3회일 때만 (225). 하드 '나눠서'는 남은 횟수만큼 75, 80, 95 를 앞에서부터 쓴다고 본다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator, List, Optional

REQUIRED = {"3성 인격": 400, "2성 인격": 150, "E.G.O": 400}
TARGETS = ("3성 인격", "2성 인격", "E.G.O")
MODES = ("노멀", "하드 몰아서", "하드 나눠서")
EXP_PER_LEVEL = 10
AFTER_BONUS_EXP = 30
NORMAL_BONUS_EXP = 45
HARD_ALL_AT_ONCE = 225
HARD_SPLIT = (75, 80, 95)
BOX_MIN, BOX_MAX, BOX_AVG = 1, 3, 2
BOXES_PER_LEVEL_FREE, BOXES_PER_LEVEL_PAID = 1, 3


def run_exps(mode: str, remaining: int) -> Iterator[int]:
    """판마다 얻는 경험치 (보너스가 끝나면 30 이 끝없이)."""
    r = max(0, int(remaining))
    if mode == "하드 몰아서":
        if r >= 3:
            yield HARD_ALL_AT_ONCE
        else:
            for _ in range(r):
                yield NORMAL_BONUS_EXP  # 쓰지 않는 경우 (UI 가 막는다)
    elif mode == "하드 나눠서":
        for v in HARD_SPLIT[: min(r, 3)]:
            yield v
    else:
        for _ in range(r):
            yield NORMAL_BONUS_EXP
    while True:
        yield AFTER_BONUS_EXP


def hard_all_at_once_ok(remaining: int) -> bool:
    return int(remaining) == 3


def add_exp(level: int, xp: int, gain: int):
    total = level * EXP_PER_LEVEL + xp + gain
    return total // EXP_PER_LEVEL, total % EXP_PER_LEVEL


def boxes_per_level(paid: bool) -> int:
    return BOXES_PER_LEVEL_PAID if paid else BOXES_PER_LEVEL_FREE


def runs_for_levels(levels: int, xp: int, mode: str, remaining: int) -> int:
    """레벨을 `levels` 개 올리는 데 필요한 거던 판수."""
    need = levels * EXP_PER_LEVEL - xp
    if need <= 0:
        return 0
    got = n = 0
    for e in run_exps(mode, remaining):
        n += 1
        got += e
        if got >= need:
            return n
    return n  # pragma: no cover


def required_fragments(target: str) -> int:
    return REQUIRED[target]


def shortfall(target: str, owned: int) -> int:
    return max(0, REQUIRED[target] - max(0, int(owned)))


def min_boxes(d: int) -> int:
    return -(-d // BOX_MAX)


@dataclass
class Plan:
    status: str  # now | confirmed | expected | more
    shortfall: int
    headline: str
    lines: List[str] = field(default_factory=list)
    runs_expected: Optional[int] = None
    runs_confirmed: Optional[int] = None
    total_boxes: tuple = (0, 0, 0)  # 보유 상자를 빼기 전 필요한 상자: 최소 / 평균 / 확정
    extra_boxes: tuple = (0, 0, 0)  # 보유 상자를 뺀 뒤 더 필요한 상자: 최소 / 평균 / 확정


def multi_shortfall(targets, owned_by_sinner) -> dict:
    """여러 개를 정가할 때 수감자별 계산. targets = [(수감자, 교환 대상)], 파편은 수감자마다 따로 쌓이므로 같은 수감자의 필요량은 합친다.
    반환: {수감자: (필요 합계, 보유, 부족)} (등장 순서 유지)"""
    need: dict = {}
    for sinner, kind in targets:
        need[sinner] = need.get(sinner, 0) + REQUIRED[kind]
    return {s: (n, max(0, int(owned_by_sinner.get(s, 0))), max(0, n - max(0, int(owned_by_sinner.get(s, 0))))) for s, n in need.items()}


def plan(target: str, owned: int, boxes: int, level: int, xp: int, paid: bool, mode: str, remaining: int) -> Plan:
    return plan_shortfall(shortfall(target, owned), boxes, level, xp, paid, mode, remaining)


def box_counts(d: int, boxes: int) -> tuple:
    """(총 필요 상자, 보유 상자를 뺀 추가 필요 상자) - 각각 (최소 3개/상자, 평균 2개/상자, 확정 1개/상자)."""
    d, boxes = max(0, int(d)), max(0, int(boxes))
    total = (-(-d // BOX_MAX), -(-d // BOX_AVG), -(-d // BOX_MIN))
    return total, tuple(max(0, t - boxes) for t in total)


def plan_shortfall(d: int, boxes: int, level: int, xp: int, paid: bool, mode: str, remaining: int) -> Plan:
    p = _plan_core(d, boxes, level, xp, paid, mode, remaining)
    p.total_boxes, p.extra_boxes = box_counts(d, boxes)
    return p


def _plan_core(d: int, boxes: int, level: int, xp: int, paid: bool, mode: str, remaining: int) -> Plan:
    boxes = max(0, int(boxes))
    if d == 0:
        return Plan("now", 0, "지금 정가 가능", ["필요한 파편을 이미 모았습니다."])
    lines = [f"부족한 파편 {d}개 (최소 {min_boxes(d)}상자, 확정 {d}상자)"]
    if boxes >= d:
        return Plan("confirmed", d, "보유 상자로 확정 가능", lines + [f"보유 상자 {boxes}개를 모두 열면 파편이 부족하지 않습니다."])
    if boxes * BOX_AVG >= d:
        return Plan("expected", d, "보유 상자 개봉 시 달성 예상", lines + [f"상자당 평균 {BOX_AVG}개 가정, 보유 상자 {boxes}개 기준입니다."])
    per = boxes_per_level(paid)
    scope = "이번 주 남은 보너스 기준"
    exp_n = -(-(d - boxes * BOX_AVG) // BOX_AVG)  # 평균 기준 더 필요한 상자
    conf_n = d - boxes
    exp_lv = -(-exp_n // per)
    conf_lv = -(-conf_n // per)
    re_ = runs_for_levels(exp_lv, xp, mode, remaining)
    rc = runs_for_levels(conf_lv, xp, mode, remaining)
    lines += [
        f"상자 {exp_n}개 더 필요 (상자당 평균 {BOX_AVG}개 가정, 예상)",
        f"확정하려면 상자 {conf_n}개 더 필요",
        f"패스 {exp_lv}레벨 더 ({'유료' if paid else '무료'} 레벨당 {per}상자)",
    ]
    return Plan("more", d, f"거던 약 {re_}판 더 (예상)", lines + [f"확정 기준 약 {rc}판 ({scope})"], re_, rc)
