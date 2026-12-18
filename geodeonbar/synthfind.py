"""합성 기프트 찾기 (화면 없이 쓰는 부분)."""
from __future__ import annotations

from typing import List

from .synthdata import SYNTH

ALL = "전체"


def _norm(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if not ch.isspace() and ch not in ".,:·-")


def search(rows: List[dict], text: str, keyword: str = ALL) -> List[dict]:
    """이름 · 재료 · 효과 · 한정 팩에서 글자가 들어 있는 합성 기프트만 (키워드 필터 포함)."""
    q = _norm(text)
    out = []
    for r in rows:
        if keyword != ALL and r["keyword"] != keyword:
            continue
        if q:
            hay = _norm(" ".join([r["name"], r["limit"], "" if r["related"].strip() == "불명" else r["related"], " ".join(r["recipe"]), r["effect"]]))
            if q not in hay:
                continue
        out.append(r)
    return out


def keywords(rows: List[dict] = SYNTH) -> List[str]:
    seen: List[str] = []
    for r in rows:
        if r["keyword"] and r["keyword"] not in seen:
            seen.append(r["keyword"])
    return seen
