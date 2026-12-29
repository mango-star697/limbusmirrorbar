"""합성 기프트 찾기 (화면 없이 쓰는 부분)."""
from __future__ import annotations

import unicodedata
from typing import List

from .synthdata import SYNTH

ALL = "전체"


def _norm(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if not ch.isspace() and ch not in ".,:·-")


_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5}


_KIND_WORDS = {"일반": "일반", "합성": "합성", "특수팩": "특수팩", "특수": "특수팩", "ex": "EX"}
KINDS = ("일반", "합성", "히든", "특수팩", "EX")
_KEYWORD_WORDS = ("화상", "출혈", "진동", "파열", "침잠", "호흡", "충전", "참격", "관통", "타격", "범용")


def split_filters(text: str):
    """검색어에서 등급(IV, Ⅲ, 4등급 ...) · 분류(일반·합성·특수팩·EX) · 키워드(화상·참격 ...)만 떼어 낸다.
    -> (남은 글자, 등급 집합, 분류 집합, 키워드 집합)"""
    grades, kinds, kws, rest = set(), set(), set(), []
    for tok in (text or "").split():
        t = unicodedata.normalize("NFKC", tok).lower().removesuffix("등급")  # Ⅳ -> iv
        if t in _ROMAN:
            grades.add(_ROMAN[t])
        elif tok.endswith("등급") and t.isdigit() and 1 <= int(t) <= 5:
            grades.add(int(t))
        elif tok.lower() in _KIND_WORDS:
            kinds.add(_KIND_WORDS[tok.lower()])
        elif tok in _KEYWORD_WORDS:
            kws.add(tok)
        else:
            rest.append(tok)
    return " ".join(rest), grades, kinds, kws


def split_grades(text: str):
    """(예전 이름) 등급 표기만 떼어 낸다. -> (남은 글자, 등급 집합)"""
    rest, grades, _kinds, _kws = split_filters(text)
    return rest, grades


_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"


def _has_jamo(q: str) -> bool:
    return any(ch in _CHO for ch in q)


def _cho_of(ch: str) -> str:
    o = ord(ch) - 0xAC00
    return _CHO[o // 588] if 0 <= o < 11172 else ch


def _jamo_find(q: str, text: str, prefix: bool = False) -> bool:
    """초성 검색: 검색어의 글자가 ㅎ ㅅ 같은 초성이면 그 초성으로 시작하는 글자와, 아니면 같은 글자와 맞춘다. (예: ㅎㅅ -> 화상, 화ㅅ -> 화상)"""
    n = len(q)
    if not n or n > len(text):
        return False
    starts = [0] if prefix else range(len(text) - n + 1)
    for st in starts:
        if all(c == t or (c in _CHO and c == _cho_of(t)) for c, t in zip(q, text[st:st + n])):
            return True
    return False


def _rank_jamo(r: dict, q: str):
    name = _norm(r["name"])
    if _jamo_find(q, name, True):
        return 1
    if _jamo_find(q, name):
        return 2
    if _jamo_find(q, _norm(" ".join(r["recipe"]))):
        return 3
    rel = "" if r["related"].strip() == "불명" else r["related"]
    if _jamo_find(q, _norm(" ".join([r["limit"], rel, r.get("pack", ""), r["effect"]]))):
        return 4
    return None


def _rank(r: dict, q: str):
    """검색어 일치 순서: 0 이름 완전 일치, 1 이름 시작, 2 이름 일부, 3 조합 재료, 4 효과·한정 팩·소속 팩. 없으면 None."""
    name = _norm(r["name"])
    if q == name:
        return 0
    if name.startswith(q):
        return 1
    if q in name:
        return 2
    if q in _norm(" ".join(r["recipe"])):
        return 3
    rel = "" if r["related"].strip() == "불명" else r["related"]
    if q in _norm(" ".join([r["limit"], rel, r.get("pack", ""), r["effect"]])):
        return 4
    return _rank_jamo(r, q) if _has_jamo(q) else None


def search(rows: List[dict], text: str, keyword: str = ALL) -> List[dict]:
    """이름 · 재료 · 효과 · 한정 팩에서 글자가 들어 있는 기프트 (분류 · 키워드 · 등급 필터 포함).

    'IV', 'III', 'Ⅳ', '4등급' 처럼 등급만, '합성', '일반', '특수팩', 'EX' 처럼 분류만, '화상', '참격' 처럼 키워드만 적어도 된다.
    결과는 이름 완전 일치 > 이름 일부 > 조합 재료 > 효과 설명 순서로 정렬한다 (검색어가 없으면 원래 순서)."""
    text, grades, kinds, kws = split_filters(text)
    if keyword in KINDS:  # 분류 목록에서 분류를 고른 경우
        kinds = kinds | {keyword}
    elif keyword != ALL:
        kws = kws | {keyword}
    q = _norm(text)
    out = []
    for n, r in enumerate(rows):
        if kws and r["keyword"] not in kws:
            continue
        if kinds and r.get("kind", "합성") not in kinds:
            continue
        if grades and r["grade"] not in grades:
            continue
        rank = _rank(r, q) if q else 0
        if rank is None:
            continue
        out.append((rank, n, r))
    out.sort(key=lambda t: (t[0], t[1]))
    return [r for _rank_, _n, r in out]


def keywords(rows: List[dict] = SYNTH) -> List[str]:
    """분류 목록에 넣을 값: 키워드들 (분류는 rows 에 합성 외 분류가 있을 때만 앞에 붙인다)."""
    seen: List[str] = [k for k in KINDS if any(r.get("kind", "합성") == k for r in rows)] if any(r.get("kind", "합성") != "합성" for r in rows) else []
    for r in rows:
        if r["keyword"] and r["keyword"] not in seen:
            seen.append(r["keyword"])
    return seen


def recipe_tokens(row: dict, rows: List[dict] = SYNTH) -> List[tuple]:
    """조합식을 ("name", 이름) / ("text", 이음 글자) 조각으로. 재료가 또 합성 기프트면 괄호로 그 재료를 풀어 준다.
    예) 생강꽃 가지 + 부치지 못한 편지(해진 우산 + 깨진 안경)"""
    by_name = {r["name"]: r for r in rows}

    def one(name: str, seen: tuple) -> List[tuple]:
        out: List[tuple] = [("name", name)]
        sub = by_name.get(name)
        if sub and sub["recipe"] and name not in seen:
            out.append(("text", "("))
            out += many(sub["recipe"], seen + (name,))
            out.append(("text", ")"))
        return out

    def many(names: List[str], seen: tuple) -> List[tuple]:
        out: List[tuple] = []
        for k, n in enumerate(names):
            if k:
                out.append(("text", " + "))
            out += one(n, seen)
        return out

    return many(row["recipe"], (row["name"],))


def recipe_text(row: dict, rows: List[dict] = SYNTH) -> str:
    """조합식 글자 (그림 없이)."""
    return "".join(t for _k, t in recipe_tokens(row, rows))
