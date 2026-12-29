"""인격 성급 (3 = 금테 000, 2 = 빨간 테두리 00, 1 = 갈색 테두리 0). 0 은 아직 모르는 인격.
보유 인격 목록 화면(수감자별)에서 카드마다 왼쪽 위 고리 개수(000 / 00 / 0)를 읽어 만들었다. identitynames.NAMES 와 같은 순서이고 길이도 같다.
새 인격이 NAMES 에 더해지면 여기에도 같은 자리에 한 값을 더한다 (모르면 0)."""
from __future__ import annotations

from typing import Dict, Optional, Tuple

RARITY: Dict[str, Tuple[int, ...]] = {
    "이상": (3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 2, 2, 2, 3, 2, 2),
    "파우스트": (3, 3, 3, 3, 3, 2, 2, 3, 3, 3, 3, 3, 2, 3, 2),
    "돈키호테": (3, 3, 3, 3, 3, 3, 2, 3, 3, 2, 3, 3, 2, 3, 2),
    "로슈": (3, 3, 3, 3, 3, 3, 3, 2, 3, 2, 3, 2, 3, 3, 2),
    "뫼르소": (3, 3, 3, 3, 3, 3, 2, 3, 2, 3, 3, 3, 3, 2, 2),
    "홍루": (3, 3, 3, 3, 3, 3, 3, 3, 3, 2, 2, 2, 3, 2, 3, 2),
    "히스클리프": (3, 3, 3, 3, 3, 3, 3, 3, 2, 3, 2, 2, 3, 3, 2, 2),
    "이스마엘": (2, 3, 3, 3, 3, 3, 3, 2, 3, 3, 3, 3, 3, 2, 2, 0),
    "로쟈": (3, 3, 3, 3, 3, 3, 2, 3, 2, 3, 3, 3, 3, 3, 2, 2),
    "싱클레어": (2, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 2, 2, 2, 3),
    "오티스": (3, 3, 3, 3, 3, 3, 2, 3, 3, 3, 3, 2, 2, 3, 2),
    "그레고르": (3, 3, 3, 3, 3, 3, 2, 3, 3, 3, 2, 3, 3, 2, 2, 3),
}


def of(sinner: str, name: str) -> int:
    """그 수감자의 그 인격 성급 (3/2/1). 모르거나 목록에 없으면 0."""
    try:
        return RARITY[sinner][__import__("geodeonbar.identitynames", fromlist=["x"]).NAMES[sinner].index(name)]
    except (KeyError, ValueError, IndexError):
        return 0


def names(sinner: str, star: int) -> list:
    """그 수감자의 star 성 인격 이름 (목록 순서)."""
    from . import identitynames as IN
    return [n for n, r in zip(IN.NAMES.get(sinner, []), RARITY.get(sinner, ())) if r == star]
