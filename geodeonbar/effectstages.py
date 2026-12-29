"""기프트 효과 글의 강화 단계 구분.

위키 원문은 강화 단계를 `* 기본 효과`, `* +`, `* ++` 한 줄로 나눈다. 이 줄이 한 줄 전체일 때만 구분자로 보고,
본문 안의 `+`나 수치(피해량 +7.5%)는 건드리지 않는다. 글 원문은 바꾸지 않고, 보여 줄 때만 단계별로 나눈다."""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

_MARK = re.compile(r"^\*\s*(기본 효과|\+{1,3})$")


def _label(token: str) -> str:
    return "기본" if token == "기본 효과" else f"{len(token)}강화"


def split_stages(effect: str) -> Optional[List[Tuple[str, str]]]:
    """[(탭 이름, 본문)] — 실제 설명이 있는 단계만. 단계 표시가 없거나 설명이 있는 단계가 하나뿐이면 None (탭 없이 본문만 보여 준다).
    그 경우 본문에서 단계 표시 줄은 plain_text 가 걷어 낸다."""
    cur: Optional[str] = None
    parts: List[Tuple[str, List[str]]] = []
    for ln in (effect or "").split("\n"):
        m = _MARK.match(ln.strip())
        if m:
            cur = _label(m.group(1))
            parts.append((cur, []))
        elif parts:
            parts[-1][1].append(ln)
    out = [(lab, "\n".join(b)) for lab, b in parts if any(x.strip() for x in b)]
    return out if len(out) >= 2 else None


def plain_text(effect: str) -> str:
    """탭을 쓰지 않을 때 보여 줄 본문: 단계 표시 줄(한 줄 전체가 표시인 줄)만 빼고 그대로."""
    return "\n".join(ln for ln in (effect or "").split("\n") if not _MARK.match(ln.strip()))
