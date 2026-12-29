"""기프트 도감 '함께 쓰는 조합': 여러 기프트를 동시에 보유할 때의 활용법 (합쳐서 새 기프트를 만드는 '조합식'과는 별개).
지금은 거울 던전 15층에서 덱의 주력 키워드와 관계없이 챙기는 조합 세 가지. 효과 문구는 조합의 이점을 요약한 것이고,
세부 발동 조건과 적용 대상은 도감의 기프트 효과 원문이 기준이다."""
from __future__ import annotations

from typing import Dict, List, NamedTuple, Optional, Tuple


class Combo(NamedTuple):
    title: str  # 효과 중심 이름 (한 줄)
    keyword: str
    gifts: Tuple[Tuple[str, bool], ...]  # (기프트 이름, 2강 명시)
    effects: Tuple[str, ...]  # 효과 줄
    extras: Tuple[Tuple[str, str, bool], ...] = ()  # 추가로 챙기기: (기프트 이름, 효과, 2강 명시)


COMBOS: Tuple[Combo, ...] = (
    Combo("공격 레벨 +5", "충전",
          (("피뢰침", True), ("충전식 장갑", True), ("야간투시경", False)),
          ("야간투시경 효과로 아군 공격 레벨 5 증가",)),
    Combo("첫 턴 호흡 보충과 공격 레벨 +15", "호흡",
          (("네뷸라이저", True), ("네잎클로버", False), ("명경지수", True)),
          ("첫 턴부터 호흡 보충 (네뷸라이저 2강, 네잎클로버)", "명경지수 2강 효과로 아군 공격 레벨 15 증가")),
    Combo("적 공격 레벨 -5", "진동",
          (("폭우", True), ("녹아내린 눈알", False)),
          ("녹아내린 눈알 효과로 적 공격 레벨 5 감소",),
          (("진실의 종", "적에게 취약 2 부여", False),)),
)


def _key(name: str) -> str:
    return "".join(ch for ch in (name or "").lower() if ch not in " \t·.,:;：'\"!?()[]-").rstrip("+")


def members(c: Combo) -> List[str]:
    """조합에 드는 모든 기프트 (기본 구성 + 추가로 챙기기)."""
    return [g for g, _ in c.gifts] + [g for g, _, _ in c.extras]


def combos_of(name: str) -> List[Combo]:
    """이 기프트가 들어 있는 조합들 (어느 기프트에서 열어도 같은 조합)."""
    k = _key(name)
    return [c for c in COMBOS if any(_key(m) == k for m in members(c))]
