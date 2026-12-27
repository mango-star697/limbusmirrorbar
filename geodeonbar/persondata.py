"""인격 도감 데이터. 지금 지원하는 조건: 탄환 획득·소모.

세 가지를 따로 관리한다.
* NAMES / KEYWORDS : 인격 이름(화면에 그대로 쓰는 표기)과 보유 키워드
* CONDITIONS       : 조건별 해당 인격 목록 (예: 탄환을 쓰는 인격). 기프트의 키워드와는 별개다.
* GIFT_CONDITIONS  : 어떤 기프트가 어떤 조건의 인격 수를 세는지 (데스페라도 -> 탄환 획득·소모)

인격은 (수감자 번호, 인격 번호) 로 구분한다. 이름이 같은 인격(료슈와 이스마엘의 LCCB 대리)도 번호가 달라 섞이지 않는다.
번호는 identityids.TABLE (편성 코드의 번호표)과 같다. 이름 표기(E.G.O::, 가운뎃점, 카포 IIII)는 인격 이름의 일부라 바꾸지 않는다."""
from __future__ import annotations

from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

PersonaId = Tuple[int, int]  # (수감자 번호 1~12, 인격 번호)

# 화면에 보이는 수감자 이름 (번호는 편성 코드의 칸 번호)
SINNER_NAMES: Dict[int, str] = {1: "이상", 4: "료슈", 5: "뫼르소", 6: "홍루", 7: "히스클리프", 8: "이스마엘",
                                9: "로쟈", 10: "싱클레어", 11: "오티스", 12: "그레고르"}
SINNER_ORDER: Tuple[int, ...] = (1, 4, 5, 6, 7, 8, 9, 10, 11, 12)

NAMES: Dict[PersonaId, str] = {
    (1, 10): "로보토미 E.G.O::엄숙한 애도",
    (1, 17): "오트쿠튀르::르누아르 B3F 건조장",
    (4, 6): "LCCB 대리",
    (4, 14): "로보토미 E.G.O::잔향·외로움",
    (5, 12): "동부 엄지 카포 IIII",
    (5, 14): "로보토미 E.G.O::호넷",
    (5, 8): "검계 우두머리",
    (6, 11): "마침표 사무소 대표",
    (7, 3): "R사 제 4무리 토끼팀",
    (7, 11): "마침표 사무소 해결사",
    (8, 4): "LCCB 대리",
    (9, 16): "거미집 엄지 아비",
    (10, 13): "동부 엄지 솔다토 II",
    (11, 14): "LCA 우제트 선봉 3팀 팀장",
    (12, 7): "쌍갈고리 해적단 부선장",
}

# 기본 키워드 (인격이 원래 가진 키워드). 기프트의 키워드와는 상관없다.
KEYWORDS: Dict[PersonaId, Tuple[str, ...]] = {
    (1, 10): ("침잠",),
    (1, 17): ("진동", "충전"),
    (4, 6): ("진동", "파열", "호흡"),
    (4, 14): ("진동", "침잠"),
    (5, 12): ("화상", "진동"),
    (5, 14): ("화상", "출혈"),
    (5, 8): ("호흡",),
    (6, 11): ("호흡",),
    (7, 3): ("출혈", "파열", "충전"),
    (7, 11): ("호흡",),
    (8, 4): ("진동", "파열"),
    (9, 16): ("화상", "진동"),
    (10, 13): ("화상", "진동"),
    (11, 14): ("진동", "침잠"),
    (12, 7): ("출혈", "호흡"),
}


class Conditional(NamedTuple):
    keyword: str
    when: str       # 화면에 쓰는 조건 글
    ego: str        # 확인할 E.G.O 이름
    min_level: int  # 필요한 해석 단계


# 조건을 채울 때만 더해지는 키워드. 인격 수에는 영향이 없다 (키워드 판정에만 쓴다).
CONDITIONAL: Dict[PersonaId, Tuple[Conditional, ...]] = {
    (1, 10): (Conditional("진동", "엄숙한 애도 E.G.O 2해석 이상 장착 시", "엄숙한 애도", 2),),
    # 호흡을 유지한 채, 조건을 채우면 출혈 인격으로도 센다
    (5, 8): (Conditional("출혈", "착영휘도[着影揮刀] E.G.O 2해석 이상 장착 시", "착영휘도[着影揮刀]", 2),),
}

# 조건별 해당 인격: 탄환을 얻거나 소모하는 인격 (장착 E.G.O 와 관계없이 이 인격이면 해당)
CONDITIONS: Dict[str, Tuple[PersonaId, ...]] = {
    "탄환 획득·소모": (
        (1, 10), (1, 17), (4, 6), (4, 14), (5, 12), (5, 14), (6, 11),
        (7, 3), (7, 11), (8, 4), (9, 16), (10, 13), (11, 14), (12, 7),
    ),
}

# 키워드 조건: 그 키워드를 가진 인격 (기본 키워드 + 조건부 키워드). 도감에 등록된 인격만 나온다.
KEYWORD_CONDITIONS: Tuple[str, ...] = ("출혈",)


def keyword_members(keyword: str) -> List[PersonaId]:
    """기본 키워드나 조건부 키워드로 이 키워드를 가진 인격들 (등록 순서)."""
    out = []
    for pid in NAMES:
        if keyword in KEYWORDS.get(pid, ()) or any(c.keyword == keyword for c in CONDITIONAL.get(pid, ())):
            out.append(pid)
    return out


def condition_for_gift_keyword(keyword: str) -> Optional[str]:
    """기프트 키워드(출혈 등) -> 인격 조건 이름 (지원하는 키워드만)."""
    return keyword if keyword in KEYWORD_CONDITIONS else None


# 이 기프트가 세는 인격 조건 (기프트 자신의 키워드와는 별개: 데스페라도의 키워드는 관통)
GIFT_CONDITIONS: Dict[str, str] = {"데스페라도": "탄환 획득·소모"}


def condition_of_gift(name: str) -> Optional[str]:
    key = "".join(ch for ch in (name or "").rstrip("+") if not ch.isspace())
    for g, c in GIFT_CONDITIONS.items():
        if "".join(g.split()) == key:
            return c
    return None


def members(condition: str) -> List[PersonaId]:
    if condition in KEYWORD_CONDITIONS:
        return keyword_members(condition)
    return list(CONDITIONS.get(condition, ()))


def by_sinner(condition: str) -> List[Tuple[int, str, List[PersonaId]]]:
    """[(수감자 번호, 수감자 이름, [인격...])] 수감자 순서대로."""
    ids = members(condition)
    out = []
    for no in SINNER_ORDER:
        mine = [p for p in ids if p[0] == no]
        if mine:
            out.append((no, SINNER_NAMES[no], mine))
    return out


def _ego_key(name: str) -> str:
    """E.G.O 이름 비교용: 공백 · 한자 괄호 · 대괄호를 뺀다 ('착영휘도[着影揮刀]' == '착영휘도')."""
    import re
    name = re.sub(r"[\[\(（【][^\]\)）】]*[\]\)）】]", "", name or "")
    return "".join(ch for ch in name if ch.isalnum()).lower()


def ego_level(equipped: Dict[str, int], ego: str) -> int:
    want = _ego_key(ego)
    return max((int(v or 0) for k, v in equipped.items() if _ego_key(k) == want), default=0)


def conditional_status(pid: PersonaId, equipped: Optional[Dict[str, int]] = None) -> Dict[str, str]:
    """조건부 키워드별 판정: 'met' / 'unmet' / 'unknown'.
    equipped = {E.G.O 이름: 해석 단계}. 편성에서 장착 여부나 단계를 알 수 없으면 None -> 'unknown' (조건 확인 필요)."""
    out: Dict[str, str] = {}
    for c in CONDITIONAL.get(pid, ()):
        if equipped is None:
            out[c.keyword] = "unknown"
        else:
            out[c.keyword] = "met" if ego_level(equipped, c.ego) >= c.min_level else "unmet"
    return out


def keywords_of(pid: PersonaId, equipped: Optional[Dict[str, int]] = None) -> List[str]:
    """기본 키워드 + 조건을 채운 조건부 키워드."""
    kws = list(KEYWORDS.get(pid, ()))
    for kw, st in conditional_status(pid, equipped).items():
        if st == "met" and kw not in kws:
            kws.append(kw)
    return kws


def has_keyword(pid: PersonaId, keyword: str, equipped: Optional[Dict[str, int]] = None) -> str:
    """이 인격이 키워드를 가졌는지: 'yes' / 'no' / 'unknown'(조건 확인 필요). 기본 키워드는 장착과 상관없이 'yes'."""
    if keyword in KEYWORDS.get(pid, ()):
        return "yes"
    st = conditional_status(pid, equipped).get(keyword)
    return {"met": "yes", "unmet": "no", "unknown": "unknown"}.get(st, "no")


def count_keyword(keyword: str, party: Sequence[PersonaId], equipped_of=None) -> Tuple[int, List[PersonaId]]:
    """편성에서 이 키워드 인격 수. equipped_of(pid) -> {E.G.O: 해석 단계} 또는 None(읽을 수 없음).
    조건부 키워드는 조건을 채워야 센다. 읽을 수 없는 인격은 세지 않고 두 번째 값(조건 확인 필요)에 모은다."""
    n, unknown = 0, []
    for p in party:
        st = has_keyword(p, keyword, equipped_of(p) if equipped_of else None)
        if st == "yes":
            n += 1
        elif st == "unknown":
            unknown.append(p)
    return n, unknown


def count_members(condition: str, party: Sequence[PersonaId]) -> Tuple[int, List[PersonaId]]:
    """편성(인격 번호 목록)에서 조건에 맞는 인격 수. 조건부 키워드를 채워도 한 명은 한 명으로만 센다.
    같은 인격이 두 번 들어와도 칸마다 따로 센다 (편성 12칸 기준). 두 번째 값은 조건 확인이 필요한 인격."""
    ids = set(CONDITIONS.get(condition, ()))
    hit = [p for p in party if p in ids]
    return len(hit), [p for p in hit if "unknown" in conditional_status(p).values()]
