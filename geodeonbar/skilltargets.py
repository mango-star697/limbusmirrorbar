"""수감자별 스킬 목표 개수 (모바일 v1.2.0 과 같은 규칙). 화면 없이 쓰는 부분.

- 수감자 12명은 게임의 수감자 번호 순서 (편성 코드의 칸 순서, 상점 아래 줄 초상화 순서와 같다).
- 목표는 (1스킬, 2스킬, 3스킬) 개수 세 개. 0 이상이고 합이 6 이어야 모바일 공유 코드에 담을 수 있다.
- 안 정한 수감자는 None (미설정). 3스킬 0개처럼 0 을 고른 것과는 다르다.
- 덱의 skills 는 항상 12칸 리스트 또는 빈 리스트(아무도 안 정함).
"""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

SINNERS = ("이상", "파우스트", "돈키호테", "료슈", "뫼르소", "홍루", "히스클리프", "이스마엘", "로쟈", "싱클레어", "오티스", "그레고르")
COUNT = len(SINNERS)
TOTAL = 6
DEFAULT: Tuple[int, int, int] = (3, 2, 1)  # 게임 기본
Combo = Tuple[int, int, int]

# 모바일 ShareCodec.SKILL_COMBOS 와 같은 순서(28가지). 코드에는 위치 + 1 을 적는다 (0 은 '정하지 않음')
COMBOS: List[Combo] = [(a, b, TOTAL - a - b) for a in range(TOTAL + 1) for b in range(TOTAL - a + 1)]
ROMAN = ("Ⅰ", "Ⅱ", "Ⅲ")


def valid(c) -> bool:
    """세 값이 모두 0 이상 정수이고 합이 6 인가 (모바일 Sinners.isValidSkills)."""
    try:
        return len(c) == 3 and all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in c) and sum(c) == TOTAL
    except TypeError:
        return False


def clean(skills) -> List[Optional[Combo]]:
    """저장된 값을 12칸 리스트로 정리한다. 잘못된 칸은 미설정, 하나도 없으면 빈 리스트."""
    out: List[Optional[Combo]] = []
    for i in range(COUNT):
        v = skills[i] if isinstance(skills, (list, tuple)) and i < len(skills) else None
        out.append(tuple(v) if v is not None and valid(v) else None)  # type: ignore[arg-type]
    return out if any(c is not None for c in out) else []


def overlay_text(c: Sequence[int]) -> str:
    """상점 오버레이 글: '목표  Ⅰ 1  Ⅱ 2  Ⅲ 3'"""
    return "목표  " + "  ".join(f"{r} {n}" for r, n in zip(ROMAN, c))
