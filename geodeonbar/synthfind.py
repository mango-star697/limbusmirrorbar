"""합성 기프트 찾기 (화면 없이 쓰는 부분)."""
from __future__ import annotations

import unicodedata
from typing import List

from .synthdata import SYNTH

ALL = "전체"


def _norm(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if not ch.isspace() and ch not in ".,:·-")


_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5}


def split_grades(text: str):
    """검색어에서 등급 표기(IV, Ⅲ, 4등급 ...)만 떼어 낸다. -> (남은 글자, 등급 집합)"""
    grades, rest = set(), []
    for tok in (text or "").split():
        t = unicodedata.normalize("NFKC", tok).lower().removesuffix("등급")  # Ⅳ -> iv
        if t in _ROMAN:
            grades.add(_ROMAN[t])
        elif tok.endswith("등급") and t.isdigit() and 1 <= int(t) <= 5:
            grades.add(int(t))
        else:
            rest.append(tok)
    return " ".join(rest), grades


def search(rows: List[dict], text: str, keyword: str = ALL) -> List[dict]:
    """이름 · 재료 · 효과 · 한정 팩에서 글자가 들어 있는 합성 기프트만 (키워드 · 등급 필터 포함).

    'IV', 'III', 'Ⅳ', '4등급' 처럼 등급만 적어도 그 등급 합성 기프트가 나온다."""
    text, grades = split_grades(text)
    q = _norm(text)
    out = []
    for r in rows:
        if keyword != ALL and r["keyword"] != keyword:
            continue
        if grades and r["grade"] not in grades:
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
