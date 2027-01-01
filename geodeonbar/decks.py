"""덱 메모: 덱(팩 리스트) 최대 15개 저장 + 공유 코드 가져오기/내보내기. (화면 코드 없음)

규칙
- 리스트의 앞 4개 = 1~4층. 칸마다 팩 1개, 순서가 중요하다.
- 5번째부터(5층~) = 순서 없는 묶음.
- 한 덱에 같은 팩은 한 번만.
- 1~4층을 다 채워야 5층 이후 팩을 고를 수 있다 (코드는 순서 있는 한 줄 리스트라서, 칸 사이를 비울 수 없다).
- 5~10층(6개, 순서 없음)과 11층 이후(5개, 순서 없음)는 따로 고른다. 팩은 총 15개(15층)까지.
- 11층 이후 팩은 앞의 10개(1~4층 + 5~10층)를 다 채운 뒤에만 고를 수 있다.
  (코드는 한 줄 리스트라서 앞 10개 뒤부터가 11층 이후가 된다.)
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import List, Optional

from . import formationcode as FC
from . import skilltargets as ST
from .sharecode import (
    MAX_LIST_NAME,
    MAX_PACK_NAME,
    MAX_PACKS,
    PackList,
    PackRef,
    ShareCodeError,
    encode_compact,
    _ID_RE,
    _has_control,
    decode,
    encode,
    encode_gdb3,
)

MAX_DECKS = 15
MAX_OBSERVED = 6  # 시작 선택 화면(최대 3개) + 별빛 기프트 관측 화면(3개)에서 고르는 기프트 수
_GIFT_ID_RE = __import__("re").compile(r"gift_[0-9a-f]{8}")
ORDERED = 4  # 1~4층 (순서 중요)
MID_END = 10  # 5~10층까지는 앞 10개
MAX_FLOOR = 15  # 덱에 담을 수 있는 팩 수 (거울 던전 15층)
MID_SLOTS = MID_END - ORDERED  # 5~10층 팩 수 (6)
LATE_SLOTS = MAX_FLOOR - MID_END  # 11층 이후 팩 수 (5)

ERROR_TEXT = {
    "NOT_A_CODE": "거던바 공유 코드가 아니에요",
    "UNSUPPORTED_VERSION": "더 새로운 코드예요. 거던바를 업데이트해 주세요",
    "CORRUPTED": "코드가 깨졌거나 일부가 빠졌어요",
    "TOO_LARGE": "코드가 너무 길어요",
    "INVALID_CONTENT": "내용을 읽을 수 없어요",
}


class DeckError(ValueError):
    """사용자에게 그대로 보여줄 수 있는 한국어 메시지를 담는다."""


def describe_share_error(e: ShareCodeError) -> str:
    return ERROR_TEXT.get(getattr(e, "kind", ""), "코드를 읽을 수 없어요")


def ref_of(pack) -> PackRef:
    return PackRef(pack.pack_id, pack.pack_name[:MAX_PACK_NAME])


def ordered(pl: PackList) -> List[PackRef]:
    return pl.packs[:ORDERED]


def mid(pl: PackList) -> List[PackRef]:
    """5~10층 (순서 없음)"""
    return pl.packs[ORDERED:MID_END]


def late(pl: PackList) -> List[PackRef]:
    """11층 이후 (순서 없음)"""
    return pl.packs[MID_END:]


def filled_slots(pl: PackList) -> int:
    return min(len(pl.packs), ORDERED)


def set_slot(pl: PackList, i: int, ref: PackRef) -> None:
    """i(0~3) 번째 칸(=i+1층)에 팩을 넣는다. 비어 있는 칸은 차례대로만 채울 수 있다."""
    if not 0 <= i < ORDERED:
        raise DeckError("순서를 정하는 건 1~4층까지예요")
    n = filled_slots(pl)
    if i > n:
        raise DeckError(f"{n + 1}층부터 차례대로 골라 주세요")
    if any(r.id == ref.id for k, r in enumerate(pl.packs) if k != i):
        raise DeckError("이 덱에 이미 들어 있는 팩이에요")
    if i == n:
        pl.packs.insert(i, ref)
    else:
        pl.packs[i] = ref


def clear_slot(pl: PackList, i: int) -> None:
    """맨 마지막으로 채운 칸만 비울 수 있다 (가운데를 비우면 층이 밀려서 헷갈리기 때문)."""
    n = filled_slots(pl)
    if len(pl.packs) > ORDERED:
        raise DeckError("5층 이후 팩을 먼저 비워 주세요")
    if i != n - 1:
        raise DeckError("마지막 칸부터 비울 수 있어요")
    pl.packs.pop(i)


def _dedupe(refs: List[PackRef], used: set) -> List[PackRef]:
    out: List[PackRef] = []
    for r in refs:
        if r.id in used:
            continue
        used.add(r.id)
        out.append(r)
    return out


def set_mid(pl: PackList, refs: List[PackRef]) -> int:
    """5~10층(순서 없음) 팩을 통째로 바꾼다. 6개가 안 차면 11층 이후 팩은 비운다 (줄이 밀리기 때문).

    비운 11층 이후 팩 개수를 돌려준다.
    """
    if filled_slots(pl) < ORDERED:
        raise DeckError("1~4층을 먼저 모두 골라 주세요")
    head = pl.packs[:ORDERED]
    old_late = late(pl)
    new_mid = _dedupe(refs, {r.id for r in head} | {r.id for r in old_late})[:MID_SLOTS]
    if len(new_mid) < MID_SLOTS:
        pl.packs = head + new_mid
        return len(old_late)
    pl.packs = head + new_mid + old_late
    return 0


def set_late(pl: PackList, refs: List[PackRef]) -> None:
    """11층 이후(순서 없음) 팩을 통째로 바꾼다. 앞의 10개가 모두 차 있어야 한다."""
    if len(pl.packs) < MID_END:
        raise DeckError("5~10층 팩 6개를 먼저 모두 골라 주세요")
    first = pl.packs[:MID_END]
    pl.packs = first + _dedupe(refs, {r.id for r in first})[:LATE_SLOTS]


def normalize_refs(repo, pl: PackList) -> PackList:
    """가져온 덱의 팩을 내 데이터의 id/이름으로 맞춘다 (id 우선, 없으면 이름). 못 찾은 팩은 그대로 둔다."""
    from .repository import normalize

    by_id = {p.pack_id: p for p in repo.packs}
    by_name = {normalize(p.pack_name): p for p in repo.packs}
    out: List[PackRef] = []
    seen = set()
    for ref in pl.packs:
        pack = by_id.get(ref.id) or (by_name.get(normalize(ref.name)) if ref.name else None)
        new = ref_of(pack) if pack else ref
        if new.id in seen:
            continue
        seen.add(new.id)
        out.append(new)
    return PackList(pl.name, out, list(pl.observed), pl.formation, list(pl.skills))


class DeckStore:
    """decks.json 에 저장되는 덱 목록."""

    def __init__(self, path):
        self.path = Path(path)
        self.decks: List[PackList] = []
        self.selected = 0
        self.reco: Optional[int] = None  # 오버레이에서 '추천'을 띄울 때 기준으로 삼는 덱 (번호)
        self.load()

    # ---------- 저장/불러오기 ----------
    def load(self) -> None:
        self.decks, self.selected, self.reco = [], 0, None
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            items = raw.get("decks", [])
        except (OSError, ValueError, AttributeError):
            return
        for d in items[:MAX_DECKS]:
            try:
                name = str(d.get("n", "")).strip()[:MAX_LIST_NAME]
                if not name or _has_control(name):
                    name = "이름 없는 덱"
                refs, seen = [], set()
                for p in d.get("p", [])[:MAX_PACKS]:
                    pid = str(p.get("i", ""))
                    title = str(p.get("t", ""))[:MAX_PACK_NAME]
                    if not _ID_RE.fullmatch(pid) or pid in seen or _has_control(title):
                        continue
                    seen.add(pid)
                    refs.append(PackRef(pid, title))
                obs = [str(g) for g in d.get("o", [])[:MAX_OBSERVED] if _GIFT_ID_RE.fullmatch(str(g))]
                fc = str(d.get("f", ""))
                try:
                    fc = FC.clean(fc) if fc and FC.decode(fc) else ""
                except FC.FormationError:
                    fc = ""
                self.decks.append(PackList(name, refs, obs, fc, ST.clean(d.get("s"))))
            except AttributeError:
                continue
        try:
            sel = int(raw.get("selected", 0))
        except (TypeError, ValueError):
            sel = 0
        self.selected = min(max(sel, 0), max(len(self.decks) - 1, 0))
        try:
            r = raw.get("reco")
            self.reco = int(r) if r is not None and 0 <= int(r) < len(self.decks) else None
        except (TypeError, ValueError):
            self.reco = None

    def save(self) -> None:
        data = {
            "v": 1,
            "selected": self.selected,
            "reco": self.reco,
            "decks": [
                {"n": d.name, "p": [{"i": r.id, "t": r.name} for r in d.packs], **({"o": list(d.observed)} if d.observed else {}), **({"f": d.formation} if d.formation else {}), **({"s": [list(c) if c is not None else None for c in d.skills]} if d.skills else {})}
                for d in self.decks
            ],
        }
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            try:
                tmp.unlink()
            except OSError:
                pass

    # ---------- 덱 관리 ----------
    def _check_room(self) -> None:
        if len(self.decks) >= MAX_DECKS:
            raise DeckError(f"덱은 {MAX_DECKS}개까지 저장할 수 있어요. 안 쓰는 덱을 지워 주세요")

    def add(self, name: Optional[str] = None) -> int:
        self._check_room()
        self.decks.append(PackList((name or f"새 덱 {len(self.decks) + 1}")[:MAX_LIST_NAME], []))
        self.selected = len(self.decks) - 1
        self.save()
        return self.selected

    def add_list(self, pl: PackList) -> int:
        """이미 만들어진 팩 리스트(예: 팩 기록)를 새 덱으로 저장한다."""
        self._check_room()
        self.decks.append(PackList(pl.name[:MAX_LIST_NAME] or f"새 덱 {len(self.decks) + 1}", list(pl.packs[:MAX_PACKS]), list(pl.observed[:MAX_OBSERVED]), pl.formation, list(pl.skills)))
        self.selected = len(self.decks) - 1
        self.save()
        return self.selected

    def duplicate(self, idx: int) -> int:
        self._check_room()
        src = self.decks[idx]
        self.decks.insert(idx + 1, PackList((src.name + " 복사")[:MAX_LIST_NAME], list(src.packs), list(src.observed), src.formation, list(src.skills)))
        if self.reco is not None and self.reco > idx:
            self.reco += 1
        self.selected = idx + 1
        self.save()
        return self.selected

    def delete(self, idx: int) -> None:
        del self.decks[idx]
        if self.reco == idx:
            self.reco = None
        elif self.reco is not None and self.reco > idx:
            self.reco -= 1
        self.selected = min(self.selected, max(len(self.decks) - 1, 0))
        self.save()

    def rename(self, idx: int, name: str) -> None:
        name = name.strip()[:MAX_LIST_NAME]
        if name and not _has_control(name):
            self.decks[idx].name = name
            self.save()

    # ---------- 관측한 E.G.O 기프트 ----------
    def set_observed(self, idx: int, gift_ids) -> bool:
        """덱에 시작 선택·관측한 기프트(최대 6개)를 붙인다. 바뀌었으면 True."""
        ids = []
        for g in gift_ids:
            if _GIFT_ID_RE.fullmatch(str(g)) and g not in ids:
                ids.append(str(g))
        ids = ids[:MAX_OBSERVED]  # 입력 순서(관측 → 시작 선택)를 유지
        pl = self.decks[idx]
        if pl.observed == ids:  # 순서(관측 -> 시작 선택)도 저장한다
            return False
        pl.observed = ids
        self.save()
        return True

    # ---------- 편성 코드 (인격 구성) ----------
    def set_formation(self, idx: int, raw: str) -> FC.Formation:
        """게임 편성 코드를 덱에 붙인다. 코드가 아니면 DeckError."""
        try:
            f = FC.decode(raw)
        except FC.FormationError as e:
            raise DeckError(str(e)) from None
        self.decks[idx].formation = FC.clean(raw)
        self.save()
        return f

    def clear_formation(self, idx: int) -> None:
        self.decks[idx].formation = ""
        self.save()

    def formation_names(self, idx: int) -> List[str]:
        code = self.decks[idx].formation
        if not code:
            return []
        try:
            return FC.names(FC.decode(code))
        except FC.FormationError:
            return []

    # ---------- 수감자별 스킬 목표 ----------
    def skills(self, idx: int) -> list:
        """덱의 스킬 목표 12칸(안 정한 칸은 None). 아무도 안 정했으면 빈 리스트."""
        return list(self.decks[idx].skills)

    def set_skills(self, idx: int, skills) -> None:
        """12칸 목표를 통째로 바꾼다. 합이 6 이 아닌 칸은 미설정으로 친다. 편성 코드와는 무관하게 수감자 번호에 붙는다."""
        self.decks[idx].skills = ST.clean(skills)
        self.save()

    def reco_skills(self) -> list:
        """오버레이 추천에 쓰는 덱의 스킬 목표 (없으면 빈 리스트)."""
        if self.reco is None or not (0 <= self.reco < len(self.decks)):
            return []
        return list(self.decks[self.reco].skills)

    # ---------- 오버레이 추천 ----------
    def set_reco(self, idx: Optional[int]) -> None:
        self.reco = idx if idx is not None and 0 <= idx < len(self.decks) else None
        self.save()

    def recommends(self, floor: Optional[int], pack_id: Optional[str]) -> bool:
        """지금 층에 뜬 팩이 추천 덱에서 이 층에 고른 팩이면 True.
        1~4층은 그 층 칸, 5~10층은 5~10층 묶음, 11층 이후는 11층 이후 묶음 안에 있어야 한다. 층을 모르면 덱 어디에든 있으면 된다."""
        if self.reco is None or not pack_id or not (0 <= self.reco < len(self.decks)):
            return False
        pl = self.decks[self.reco]
        if floor is None:
            return any(r.id == pack_id for r in pl.packs)
        if floor <= ORDERED:
            return len(pl.packs) >= floor and pl.packs[floor - 1].id == pack_id
        group = mid(pl) if floor <= MID_END else late(pl)
        return any(r.id == pack_id for r in group)

    # ---------- 공유 코드 ----------
    def export_code(self, idx: int, repo=None) -> str:
        pl = self.decks[idx]
        if not pl.packs:
            raise DeckError("팩을 1개 이상 고른 뒤에 코드를 만들 수 있어요")
        if repo is not None and pl.skills:  # 스킬 목표가 있으면 모바일이 읽을 수 있는 GDB3 로 (짧은 코드에는 못 담는다)
            full = encode_gdb3(pl, repo)
            if full is not None:
                return full
        if repo is not None:
            short = encode_compact(pl, repo)  # 짧은 코드(GDS 또는 GDB2). 데이터에 없는 팩이 끼어 있으면 예전 형식으로
            if short is not None:
                return short
        return encode(pl)

    def import_code(self, raw: str, repo=None) -> int:
        """코드를 읽어 새 덱으로 추가한다. 형식이 틀리면 ShareCodeError, 자리가 없으면 DeckError."""
        pl = decode(raw, repo)
        self._check_room()
        if repo is not None:
            pl = normalize_refs(repo, pl)
        self.decks.append(PackList(pl.name, list(pl.packs), skills=list(pl.skills)))  # 모바일 코드의 스킬 목표는 그대로 가져온다
        self.selected = len(self.decks) - 1
        self.reco = self.selected  # 가져온 덱은 바로 오버레이 추천 기준으로 쓴다
        self.save()
        return self.selected
