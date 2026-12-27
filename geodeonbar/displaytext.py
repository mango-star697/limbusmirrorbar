"""화면에 보이는 글을 만드는 공통 규칙. 새 화면을 만들 때도 여기 함수를 쓰거나 같은 기준을 따른다.

* 문장을 가운뎃점(·)으로 이어 붙이지 않는다. 주 문구와 보조 문구는 줄이나 열로 나눈다.
* 진행률은 `받는 중 82%` 처럼 쓴다 (`받는 중 · 82%`, `받는 중… 82%` 아님).
* 게임 데이터(기프트·팩 이름의 `뽕.황`, `E.G.O` 같은 정식 표기, 효과 원문, 조합식의 `+`)는 건드리지 않는다.
  여기서 지우는 것은 '화면을 만들 때 우리가 덧붙인' 구분 기호뿐이다."""
from __future__ import annotations

import re
from typing import NamedTuple

SEP = " · "  # 예전에 덧붙이던 구분 기호 (표시용 글에서만 지운다)
_FLOOR = re.compile(r"^(?P<floor>\d+|\?)층 · (?P<rest>.*)$")


class StatusParts(NamedTuple):
    floor: str  # '5층' (없으면 "")
    main: str   # 주 상태: '화면 대기 중'
    sub: str    # 보조 문구: '고유 기프트 없음 (보유 0개)'


def tidy(text: str) -> str:
    """화면용 문장에서 우리가 덧붙인 ' · ' 를 공백으로 바꾼다 (게임 이름 안의 · 는 앞뒤 공백이 없어서 그대로 남는다)."""
    return re.sub(r"\s+·\s+", " ", text or "").strip()


def progress(label: str, done: int, total: int) -> str:
    """`받는 중 82%`"""
    pct = done * 100 // total if total else 0
    return f"{label} {pct}%"


def split_status(text: str) -> StatusParts:
    """워커가 보내는 '상태  |  5층 · 팩 이름 (보유 N개)' 를 층 / 주 상태 / 보조 문구로 나눈다.
    상태 쪽에 '3층 · 팩 이름 (탐사 현황)' 처럼 층이 또 들어 있으면 가운뎃점 없이 이어서 주 상태로 쓴다."""
    parts = [p.strip() for p in (text or "").split("|") if p.strip()]
    floor, sub = "", ""
    if parts:
        m = _FLOOR.match(parts[-1])
        if m:
            floor, sub = f"{m.group('floor')}층", m.group("rest").strip()
            parts = parts[:-1]
    main = tidy(" ".join(parts))
    if not main and sub:  # 상태 글이 없으면 보조 문구가 곧 주 문구
        main, sub = sub, ""
    return StatusParts(floor, main, sub)
