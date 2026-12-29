"""기프트 도감에서 찾을 전체 기프트 목록 (합성 + 일반 + 특수팩 + EX).

합성 기프트는 효과·조합식을, 기본 7키워드·일반·특수팩 기프트는 위키에서 옮긴 효과·강화 여부를 갖는다.
등급은 팩 기프트가 가진 값, 없으면 위키 기준 값(egoicons.tier_of)을 쓴다."""
from __future__ import annotations

from typing import Dict, Iterable, List

from . import egoicons, keywordicons
from .cursedgifts import BEFORE, CURSED, PACK_ONLY, RELEASED, STATUS
from .hiddendata import HIDDEN
from .basickwdata import info as basic_info
from .extremedata import info as extreme_info
from .generalgiftdata import info as general_info
from .packgiftdata import info as pack_info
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
            gen.append(_row(n, "일반", _TIER_NUM.get(t, 0)))
    pk: List[dict] = []
    pack_gifts = list(pack_gifts)  # 두 번 훑으니 목록으로
    packs_of: Dict[str, List[str]] = {}  # 같은 기프트가 나오는 팩들 (BokGak 팩은 기본 팩과 하나로)
    for pack, n, tier in pack_gifts:
        base = pack.replace(" BokGak", "").strip()
        lst = packs_of.setdefault(_key(n.rstrip("+")), [])
        if base not in lst:
            lst.append(base)
    for pack, n, tier in pack_gifts:
        k = _key(n.rstrip("+"))
        if n.endswith("+") or k in seen:
            continue
        seen[k] = -1
        row = _row(n, "특수팩", _TIER_NUM.get(egoicons.tier_of(n), 0) or int(tier or 0), ", ".join(packs_of[k]))
        pi = pack_info(n)
        if pi:  # 나무위키에서 옮긴 등급 · 강화 가능 여부 · 효과 · 전용 키워드
            row["grade"] = pi["grade"] or row["grade"]
            row["effect"] = pi["effect"]
            row["kw"] = [list(x) for x in pi["kw"]]
            row["enh"] = pi["enh"]
        pk.append(row)
    allrows = rows + ex + gen + pk
    for row in allrows:  # 일반 기프트(참격·관통·타격·범용·잔영 등): 등급 · 강화 여부 · 효과
        gi = general_info(row["name"])
        if gi and row["kind"] in ("일반", "EX", "히든"):
            row["enh"] = gi["enh"]
            if not row["effect"]:
                row["effect"] = gi["effect"]
            if row["kind"] == "일반" and isinstance(gi["grade"], int):
                row["grade"] = gi["grade"]
    for row in allrows:  # 기본 7키워드 기프트: 강화 여부 · 효과 (이미 효과가 있는 합성 기프트의 글은 그대로 두고 강화 여부만 채운다)
        bi = basic_info(row["name"])
        if bi and row["kind"] in ("일반", "합성", "EX", "히든"):
            row.setdefault("enh", bi["enh"])
            if not row["effect"]:
                row["effect"] = bi["effect"]
            if row["kind"] == "일반" and isinstance(bi["grade"], int) and bi["grade"]:
                row["grade"] = bi["grade"]
    for row in allrows:  # 익스트림 테마팩 보스 기프트: 얻는 팩 · 강화 여부 · 효과 · 전용 키워드 (이미 있는 값은 그대로, 비어 있는 것만 채운다)
        xi = extreme_info(row["name"])
        if xi and row["kind"] in ("일반", "특수팩"):
            row["extreme"] = True
            row.setdefault("enh", xi["enh"])
            if not row["effect"]:
                row["effect"] = xi["effect"]
            if not row["pack"]:
                row["pack"] = xi["pack"]
            if len(row["kw"] or []) < len(xi["kw"]):
                row["kw"] = [list(k) for k in xi["kw"]]
    for row in allrows:  # 저주 E.G.O 기프트: 저주 효과 + 해제 후 기프트 (일반 · 특수팩 어디에 있어도)
        n = row["name"]
        if n in CURSED:
            row["effect"], row["curse_to"] = CURSED[n]
        elif n in BEFORE:
            row["curse_from"] = BEFORE[n]
            row["effect"] = RELEASED.get(n, "")
        if n in STATUS:
            row["kw"] = [list(x) for x in STATUS[n]]
        if n in PACK_ONLY:
            row["pack"] = PACK_ONLY[n]
    return allrows


def from_repo(repo) -> List[dict]:
    return build(
        (g.name for g in repo.general),
        ((p.pack_name, g.name, g.tier) for p in repo.packs for g in p.gifts),
    )


# 조합식에 이름 하나가 아니라 묶음으로 적힌 재료: 합성 기프트 -> 그 묶음에 들어가는 기프트들 (달의 기억: 키워드 조각 7종 중 서로 다른 2종)
POOL_INGREDIENTS: Dict[str, List[str]] = {
    "달의 기억": [f"{k} 조각" for k in ("업화", "매혹", "타성", "욕망", "잠식", "교만", "마찰")],
}


def used_in(name: str, rows: List[dict]) -> List[dict]:
    """이 기프트를 재료로 쓰는 합성 기프트들."""
    k = _key(name)
    return [r for r in rows if any(_key(x) == k for x in r["recipe"]) or any(_key(x) == k for x in POOL_INGREDIENTS.get(r["name"], ()))]
