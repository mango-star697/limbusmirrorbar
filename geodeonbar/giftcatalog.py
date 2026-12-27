"""기프트 도감에서 찾을 전체 기프트 목록 (합성 + 일반 + 특수팩 + EX).

합성 기프트만 효과·조합식을 갖고 있고, 나머지는 이름 · 등급 · 키워드(· 속한 팩)만 있다.
등급은 팩 기프트가 가진 값, 없으면 위키 기준 값(egoicons.tier_of)을 쓴다."""
from __future__ import annotations

from typing import Dict, Iterable, List

from . import egoicons, keywordicons
from .cursedgifts import BEFORE, CURSED, RELEASED, TRIGGER
from .hiddendata import HIDDEN
from .synthdata import SYNTH

KINDS = ("일반", "합성", "히든", "특수팩", "EX")  # 도감 분류 (검색창에 적거나 분류 목록에서 고른다)
_TIER_NUM = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}


def _key(name: str) -> str:
    return "".join(ch for ch in (name or "").lower() if ch not in " \t·.,:;：'\"!?()[]-")


def _row(name: str, kind: str, grade: int = 0, pack: str = "") -> dict:
    return {
        "name": name, "kind": kind, "grade": grade, "keyword": keywordicons.keyword_of(name) or "",
        "limit": "", "related": "", "recipe": [], "effect": "", "note": "", "pack": pack,
        "kw": "", "group": "",
    }


def build(general_names: Iterable[str] = (), pack_gifts: Iterable[tuple] = ()) -> List[dict]:
    """general_names: 일반 기프트 이름들, pack_gifts: (팩 이름, 기프트 이름, 등급 숫자) 들.
    합성 기프트가 먼저, 그 뒤에 EX · 일반 · 특수팩 순서."""
    rows: List[dict] = []
    seen: Dict[str, int] = {}
    for r in SYNTH:
        rr = dict(r, kind="합성", pack="")
        seen[_key(r["name"])] = len(rows)
        rows.append(rr)
    for h in HIDDEN:  # 히든 기프트: 효과는 있고 조합식은 없다
        seen[_key(h["name"])] = len(rows)
        rows.append(dict(_row(h["name"], "히든", h["grade"]), keyword=h["keyword"], limit=h["limit"], effect=h["effect"], kw=[]))
    ex: List[dict] = []
    gen: List[dict] = []
    for n in general_names:
        k = _key(n.rstrip("+"))
        if n.endswith("+") or k in seen:  # 강화형(+)은 기본형 하나로 보여 준다
            continue
        seen[k] = -1
        t = egoicons.tier_of(n)
        if t == "EX":
            ex.append(_row(n, "EX"))
        else:
            row = _row(n, "일반", _TIER_NUM.get(t, 0))
            if n in CURSED:  # 저주 상태 기프트: 저주 효과 + 해제 후 기프트
                row["effect"] = TRIGGER + "\n" + CURSED[n][0]
                row["curse_to"] = CURSED[n][1]
            elif n in RELEASED:  # 저주가 풀려 얻는 기프트
                row["effect"] = RELEASED[n]
                row["curse_from"] = BEFORE[n]
            gen.append(row)
    pk: List[dict] = []
    for pack, n, tier in pack_gifts:
        k = _key(n.rstrip("+"))
        if n.endswith("+") or k in seen:
            continue
        seen[k] = -1
        pk.append(_row(n, "특수팩", _TIER_NUM.get(egoicons.tier_of(n), 0) or int(tier or 0), pack))
    return rows + ex + gen + pk


def from_repo(repo) -> List[dict]:
    return build(
        (g.name for g in repo.general),
        ((p.pack_name, g.name, g.tier) for p in repo.packs for g in p.gifts),
    )


def used_in(name: str, rows: List[dict]) -> List[dict]:
    """이 기프트를 재료로 쓰는 합성 기프트들."""
    k = _key(name)
    return [r for r in rows if any(_key(x) == k for x in r["recipe"])]
