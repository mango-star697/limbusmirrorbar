"""팩 이름 검색 (화면 없이 쓰는 부분).

이름 일부('정기'), 초성('ㅇㄴㄹ' -> 억눌린 분노), 줄임말('워살' -> 워프특급 살인사건, '헬치' -> 헬스치킨),
글자를 건너뛴 줄임말('시살시' / 'ㅅㅅㅅ' -> 시간살인시간), 숫자('5' -> 5호선)로 찾는다.
'복각'은 팩 이름 뒤 별명에도 들어 있어서 '시살시 복각'처럼 띄어 쓰면 복각 팩만 남는다.
글자는 한 글자씩 비교하고, 검색어의 초성(ㅅ, ㅇ ...)은 그 자리의 글자 초성과 맞으면 통과한다."""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable, List, Optional, Tuple

_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
# 스토리 장 팩 (게임 데이터에는 장 정보가 없어서 여기에 둔다 — 동기화해도 유지된다. 10장은 아직 패치 전)
CHAPTER_PACKS = {
    1: "속하지 못하는", 2: "사랑할 수 없는", 3: "마주하지 않는", 4: "변하지 않는", 5: "악으로 규정되는",
    6: "마음이 어긋나는", 7: "꿈이 끝나는", 8: "바라볼 수밖에 없는", 9: "끊어지지 않는",
}
_CHAPTER_Q = re.compile(r"^(\d+)장(?:팩)?$")
_SKIP = re.compile(r"[\s.,:·\-_/()\[\]【】'\"]+")


def _fold(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").lower()  # NFKC 는 ㅇ 같은 초성 글자를 다른 글자로 바꿔 버려서 쓰지 않는다


def norm(s: str) -> str:
    return _SKIP.sub("", _fold(s))


def tokens(s: str) -> List[str]:
    return [t for t in _SKIP.split(_fold(s)) if t]


def cho_of(ch: str) -> str:
    """한글 글자의 초성 (한글이 아니면 빈 글자)."""
    o = ord(ch) - 0xAC00
    return _CHO[o // 588] if 0 <= o < 11172 else ""


def _eq(q: str, n: str) -> bool:
    return q == n or (q in _CHO and cho_of(n) == q)


def _at(q: str, name: str, i: int) -> bool:
    """name[i:] 가 q 로 (글자 단위로) 시작하는가."""
    return len(q) <= len(name) - i and all(_eq(c, name[i + k]) for k, c in enumerate(q))


def _contains(q: str, name: str) -> Optional[int]:
    for i in range(len(name) - len(q) + 1):
        if _at(q, name, i):
            return i
    return None


def _subseq(q: str, name: str) -> bool:
    j = 0
    for c in name:
        if j < len(q) and _eq(q[j], c):
            j += 1
    return j == len(q)


def _word_initials(q: str, toks: List[str]) -> bool:
    """검색어를 앞 단어부터 차례로, 단어마다 앞글자 몇 개씩 잘라 쓴 줄임말인가. ('워살' = 워프특급 + 살인사건)"""
    def go(p: int, t: int) -> bool:
        if p == len(q):
            return True
        if t == len(toks):
            return False
        tok = toks[t]
        for k in range(1, min(len(tok), len(q) - p) + 1):
            if _at(q[p:p + k], tok, 0) and go(p + k, t + 1):
                return True
        return False

    return go(0, 0)


def rank_text(q: str, text: str) -> Optional[int]:
    """검색어 한 덩이(q, 공백 없음)가 이름 한 가지(text)와 맞는 정도: 0 이름 시작, 1 이름 일부, 2 단어별 앞글자, 3 글자 건너뛰기. 안 맞으면 None."""
    name = norm(text)
    if not q or not name:
        return None
    pos = _contains(q, name)
    if pos == 0:
        return 0
    if pos is not None:
        return 1
    if len(q) >= 2:
        if _word_initials(q, tokens(text)):
            return 2
        if _subseq(q, name):
            return 3
    return None


def rank(pack, query: str) -> Optional[int]:
    """팩(pack_name, aliases) 이 검색어와 맞는 정도 (작을수록 먼저). 띄어 쓴 덩이는 모두 맞아야 한다."""
    qs = [norm(t) for t in _fold(query).split()]
    qs = [q for q in qs if q]
    if not qs:
        return 0
    names = [pack.pack_name] + list(getattr(pack, "aliases", []) or [])
    if any(_CHAPTER_Q.match(q) for q in qs):
        qs = [q for q in qs if q != "팩"]  # '5장 팩'
    worst = 0
    for q in qs:
        m = _CHAPTER_Q.match(q)
        if m:  # '1장', '1장팩' -> 그 장의 팩
            if CHAPTER_PACKS.get(int(m.group(1))) != pack.pack_name:
                return None
            continue
        best = None
        for nm in names:
            r = rank_text(q, nm)
            if r is not None and (best is None or r < best):
                best = r
        if best is None:
            return None
        worst = max(worst, best)
    return worst


def search(packs: Iterable, query: str) -> List:
    """검색어에 맞는 팩들 (맞는 정도 순, 같으면 원래 순서). 검색어가 비면 그대로."""
    packs = list(packs)
    if not norm(query):
        return packs
    scored: List[Tuple[int, int, object]] = []
    for n, p in enumerate(packs):
        r = rank(p, query)
        if r is not None:
            scored.append((r, n, p))
    if scored and min(r for r, _n, _p in scored) < 3:  # 이름에 제대로 맞는 팩이 있으면 글자 건너뛰기로 걸린 팩은 뺀다 (ㅇㅁㄷ -> 우미다 계열만)
        scored = [t for t in scored if t[0] < 3]
    scored.sort(key=lambda t: (t[0], t[1]))
    return [p for _r, _n, p in scored]
