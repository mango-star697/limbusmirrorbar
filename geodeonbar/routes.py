"""한 판에서 층마다 어떤 팩이 나왔는지 기록한다 (팩 기록). 지난 판은 최근 10개까지 남긴다.

- 화면에서 읽은 '층'과 '팩'이 둘 다 있을 때만 기록한다. (층마다 팩 하나)
- 한 판에 같은 팩은 나오지 않으므로, 이미 다른 층에 적힌 팩은 다시 적지 않는다. (잘못 읽은 값 방지)
- 층이 거꾸로 가거나(예: 5층 -> 1층) 1층에서 새로 시작하면 새 판으로 보고 지난 판 목록으로 넘긴다.
- 앱을 껐다 켜거나 판 도중에 켰을 때, 파일에 남아 있던 예전 판 기록이 지금 판과 섞이지 않게 한다
  (오래됐거나, 지금 읽은 층/팩과 맞지 않으면 예전 판으로 넘기고 새로 적는다).
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import decks as D
from .sharecode import MAX_PACK_NAME, PackList, PackRef

MAX_HISTORY = 10
MAX_FLOOR = D.MAX_FLOOR
STALE_SECONDS = 3 * 3600  # 이보다 오래 전에 마지막으로 적은 이번 판 기록은 예전 판으로 본다
_GIFT_RE = re.compile(r"gift_[0-9a-f]{8}")
_PARTY_RE = re.compile(r"party_[0-9]{10,}_[0-9]{2}\.png")
MAX_BLESSING = 30
START_KEY = 0  # gifts 의 0번 = 시작할 때 관측한 기프트
MAX_START_PICK = 3  # 시작 선택 화면에서 고르는 기프트 수
PICK_KEY = -1  # gifts 의 -1번 = 시작 선택 화면에서 고른 기프트


class RouteLog:
    CONFIRM = 3  # 같은 (층, 팩)이 이만큼 읽혀야 적는다 (화면이 어둡거나 글자가 흐릴 때 한두 번 잘못 읽는 것 방지)

    def __init__(self, path, confirm: int = 3):
        self.path = Path(path)
        self.confirm = max(1, int(confirm))
        self._votes: Dict[str, Dict[int, int]] = {}  # 팩 id -> {층: 읽힌 횟수}
        self.current: Dict[int, PackRef] = {}
        self.history: List[dict] = []  # {"at": 시각, "packs": [[층, id, 이름], ...]}
        self.updated = 0.0  # 이번 판 기록을 마지막으로 바꾼 시각
        self._stale_check = False  # 파일에서 불러온 기록이 지금 판의 것인지 아직 확인 안 함
        # ---- 층별 상세 (이번 판) ----
        self.times: Dict[int, float] = {}  # 층 -> 그 층에 들어온 시각 (판 도중에 켠 첫 층은 모름)
        self.gifts: Dict[int, List[str]] = {}  # 층 -> 그 층에서 먹은 기프트 id (0 = 시작 관측)
        self.blessings: Dict[int, str] = {}  # 층 -> 고른 가호 (직접 적음)
        self.unknown: List[str] = []  # 보유 목록에서 읽었지만 어느 층에서 먹었는지 모르는 기프트
        self.ended = 0.0  # 탐사 완료 시각
        self.run_blessings: List[int] = []  # 시작 가호 10개의 단계 (0 없음 / 1 + / 2 ++), 없으면 []
        self.party_names: List[str] = []  # 인격 이름 12칸 (수감자 순서, 모르면 '')
        self.party_manual: List[int] = []  # 이름을 직접 고른 칸 (이 칸은 목록 그림으로 보여주고, 자동으로 읽은 이름이 덮어쓰지 않는다)
        self.party: List[str] = []  # 이번 판 인격 그림 파일 이름 (최대 12, 편성 순서)
        self._first_seen: Dict[Tuple[str, int], float] = {}
        self.owner_lookup = None  # 기프트 id -> 그 기프트가 나오는 팩 id/이름 집합 (화면 쪽에서 넣어 줌)
        self.load()

    # ---------- 저장 / 불러오기 ----------
    @staticmethod
    def _parse(items) -> Dict[int, PackRef]:
        out: Dict[int, PackRef] = {}
        seen = set()
        for it in items or []:
            try:
                fl, pid, name = int(it[0]), str(it[1]), str(it[2])[:MAX_PACK_NAME]
            except (TypeError, ValueError, IndexError):
                continue
            if not 1 <= fl <= MAX_FLOOR or not pid or pid in seen or fl in out:
                continue
            seen.add(pid)
            out[fl] = PackRef(pid, name)
        return out

    @staticmethod
    def _parse_detail(raw) -> dict:
        """times / gifts / blessings / unknown / end 를 검증해서 읽는다 (파일이 이상해도 앱이 죽지 않게)."""
        out = {"times": {}, "gifts": {}, "blessings": {}, "unknown": [], "end": 0.0, "party": [], "pnames": [], "pm": [], "bl": [], "sm": False}
        if not isinstance(raw, dict):
            return out
        for k, v in (raw.get("times") or {}).items():
            try:
                f, t = int(k), float(v)
            except (TypeError, ValueError):
                continue
            if 1 <= f <= MAX_FLOOR and t > 0:
                out["times"][f] = t
        seen = set()
        for k, v in (raw.get("gifts") or {}).items():
            try:
                f = int(k)
            except (TypeError, ValueError):
                continue
            if not PICK_KEY <= f <= MAX_FLOOR or not isinstance(v, list):
                continue
            ids = []
            for g in v[:40]:
                g = str(g)
                if _GIFT_RE.fullmatch(g) and g not in seen:
                    seen.add(g)
                    ids.append(g)
            if ids:
                out["gifts"][f] = ids
        for k, v in (raw.get("blessings") or {}).items():
            try:
                f = int(k)
            except (TypeError, ValueError):
                continue
            v = str(v).strip()[:MAX_BLESSING]
            if 1 <= f <= MAX_FLOOR and v and not any(ord(c) < 0x20 for c in v):
                out["blessings"][f] = v
        out["unknown"] = [str(g) for g in (raw.get("unknown") or [])[:200] if _GIFT_RE.fullmatch(str(g)) and str(g) not in seen]
        bl = raw.get("bl") or []
        out["bl"] = [min(max(int(v), 0), 2) for v in bl[:10] if isinstance(v, (int, float))] if len(bl) == 10 else []
        out["pnames"] = [str(x)[:60] for x in (raw.get("pnames") or [])[:12]]
        out["pm"] = sorted({int(x) for x in (raw.get("pm") or [])[:12] if isinstance(x, int) and 0 <= x < 12})
        out["party"] = [str(x) for x in (raw.get("party") or [])[:12] if _PARTY_RE.fullmatch(str(x))]
        out["sm"] = raw.get("sm") is True  # 시작 기프트를 직접 고쳤다 (다시 켜도 화면 값이 덮어쓰거나 붙지 않게)
        try:
            out["end"] = float(raw.get("end", 0) or 0)
        except (TypeError, ValueError):
            pass
        return out

    def _detail_dump(self) -> dict:
        d = {
            "times": {str(f): t for f, t in sorted(self.times.items())},
            "gifts": {str(f): list(g) for f, g in sorted(self.gifts.items()) if g},
            "blessings": {str(f): b for f, b in sorted(self.blessings.items())},
            "unknown": list(self.unknown),
            "end": self.ended,
            "party": list(self.party),
            "pnames": list(self.party_names) if any(self.party_names) else [],
            "pm": list(self.party_manual) if any(self.party_names) else [],
            "bl": list(self.run_blessings),
            "sm": bool(getattr(self, "_start_manual", False)),
        }
        return {k: v for k, v in d.items() if v}

    def load(self) -> None:
        self.current, self.history = {}, []
        self.updated, self._stale_check = 0.0, False
        self.times, self.gifts, self.blessings, self.unknown, self.ended, self.party = {}, {}, {}, [], 0.0, []
        self.party_names, self.party_manual = [], []
        self.run_blessings = []
        self._start_manual = False
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.current = self._parse(raw.get("current"))
            self.updated = float(raw.get("t", 0) or 0)
            self._stale_check = bool(self.current)
            det = self._parse_detail(raw.get("detail"))
            self.times, self.gifts, self.blessings = det["times"], det["gifts"], det["blessings"]
            self.unknown, self.ended, self.party = det["unknown"], det["end"], det["party"]
            self.party_names, self.party_manual = det["pnames"], det["pm"]
            self.run_blessings = det["bl"]
            self._start_manual = bool(det["sm"])
            for h in raw.get("history", [])[-MAX_HISTORY:]:
                packs = self._parse(h.get("packs"))
                if packs:
                    entry = {"at": float(h.get("at", 0)), "packs": self._dump(packs)}
                    entry.update({k: v for k, v in self._parse_detail(h).items() if v})
                    self.history.append(entry)
        except (OSError, ValueError, AttributeError, TypeError):
            self.current, self.history = {}, []
            self.updated, self._stale_check = 0.0, False
            self.times, self.gifts, self.blessings, self.unknown, self.ended, self.party = {}, {}, {}, [], 0.0, []
            self.party_names, self.party_manual = [], []
            self.run_blessings = []
            self._start_manual = False

    @staticmethod
    def _dump(route: Dict[int, PackRef]) -> list:
        return [[f, r.id, r.name] for f, r in sorted(route.items())]

    def save(self) -> None:
        data = {"v": 2, "t": self.updated, "current": self._dump(self.current), "detail": self._detail_dump(),
                "history": self.history[-MAX_HISTORY:]}
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass

    # ---------- 기록 ----------
    def observe(self, floor: Optional[int], pack_id: Optional[str], name: str = "") -> bool:
        """화면에서 읽은 (층, 팩)을 적는다. 바뀐 게 있으면 True.

        같은 값이 여러 번 읽혀야 적고, 한 팩이 여러 층으로 읽히면 가장 많이 읽힌 층을 쓴다.
        (이미 잘못 적힌 층도 나중에 더 많이 읽힌 층으로 고쳐진다.)
        """
        if floor is None or not pack_id or not 1 <= int(floor) <= MAX_FLOOR:
            return False
        floor = int(floor)
        votes = self._votes.setdefault(pack_id, {})
        votes[floor] = votes.get(floor, 0) + 1
        self._first_seen.setdefault((pack_id, floor), time.time())
        cur = next((f for f, r in self.current.items() if r.id == pack_id), None)
        best = max(votes, key=lambda f: (votes[f], f == cur))  # 동률이면 이미 적힌 층을 유지
        if votes[best] < self.confirm:
            return False
        floor = best
        if self._stale_check:
            self._stale_check = False
            if self._is_stale(floor, pack_id):
                self.archive()
        if self.current:
            top = max(self.current)
            if floor < top or (floor == 1 and top > 1):
                # 잘못 적힌 기록 때문에 새 판으로 오해하지 않게, 이 팩 자신이 적힌 층은 빼고 따진다
                others = [f for f, r in self.current.items() if r.id != pack_id]
                if others and (floor < max(others) or (floor == 1 and max(others) > 1)):
                    self.archive()
        changed = False
        fresh = not self.current  # 이 기록이 이번 판의 첫 층이다
        for f, r in list(self.current.items()):
            if r.id == pack_id and f != floor:
                del self.current[f]  # 더 많이 읽힌 층으로 옮긴다
                self.times.pop(f, None)
                changed = True
        old = self.current.get(floor)
        if old is not None and old.id != pack_id:
            if votes[floor] < self._votes.get(old.id, {}).get(floor, 0):
                return changed
        if old is None or old.id != pack_id:
            self.current[floor] = PackRef(pack_id, (name or pack_id)[:MAX_PACK_NAME])
            changed = True
            # 층에 들어온 시각. 판 도중에 켠 첫 층은 언제 들어왔는지 모르니 적지 않는다
            if floor not in self.times and not (fresh and floor > 1):
                self.times[floor] = self._first_seen.get((pack_id, floor), time.time())
        if changed:
            self.infer_unknown()
            self.updated = time.time()
            self.save()
        return changed

    def _is_stale(self, floor: int, pack_id: str) -> bool:
        """파일에서 불러온 이번 판 기록이 지금 보고 있는 판의 것이 아닌 것 같은가 (앱을 판 도중에 켠 경우 등)."""
        if not self.current:
            return False
        if self.updated and time.time() - self.updated > STALE_SECONDS:
            return True  # 마지막 기록이 몇 시간 전이면 예전 판
        here = self.current.get(floor)
        if here is not None and here.id != pack_id:
            return True  # 같은 층에 다른 팩이 적혀 있다 = 다른 판
        placed = next((f for f, r in self.current.items() if r.id == pack_id), None)
        return placed is not None and placed != floor  # 같은 팩이 다른 층에 적혀 있다 = 다른 판

    def archive(self) -> bool:
        """지금 판을 지난 판 목록으로 넘기고 비운다."""
        if not self.current:
            return False
        entry = {"at": time.time(), "packs": self._dump(self.current)}
        detail = self._detail_dump()
        if "end" not in detail and self.times:
            detail["end"] = self.updated or time.time()  # 끝 신호가 없었으면 마지막으로 기록한 시각을 끝으로 본다
        entry.update(detail)
        self.history.append(entry)
        self.history = self.history[-MAX_HISTORY:]
        self._reset_current()
        self.save()
        self._prune_party_files()
        return True

    def _reset_current(self) -> None:
        self.current, self._votes, self._first_seen = {}, {}, {}
        self.times, self.gifts, self.blessings, self.unknown, self.ended, self.party = {}, {}, {}, [], 0.0, []
        self.party_names, self.party_manual = [], []
        self.run_blessings = []
        self._start_seen = {}
        self._start_manual = False  # 시작 기프트를 직접 고쳤으면 화면에서 읽은 값으로 덮어쓰지 않는다

    def new_run(self) -> bool:
        """'새 판 시작' 명령: 기록이 있으면 지난 판으로 넘기고, 없어도(1층 기록 전) 시작 선택·수동 편집 상태를 비운다."""
        archived = self.archive()
        if not archived:
            self._reset_current()
            self.save()
        return archived

    def clear_current(self) -> None:
        self._reset_current()
        self.save()
        self._prune_party_files()

    # ---------- 층별 상세: 먹은 기프트 / 걸린 시간 / 가호 (이번 판) ----------
    def _assigned(self) -> set:
        return {g for ids in self.gifts.values() for g in ids}

    def _touch(self) -> None:
        self.updated = time.time()
        self.save()

    def add_gifts(self, floor: Optional[int], ids, start: bool = False) -> bool:
        """화면에서 읽은 기프트를 그 층에 적는다 (이미 어느 층에든 적힌 기프트는 건너뜀). start=True 면 '시작 관측'."""
        key = START_KEY if start else (int(floor) if floor is not None and 1 <= int(floor) <= MAX_FLOOR else None)
        done = self._assigned()
        changed = False
        for g in sorted(ids):
            if not _GIFT_RE.fullmatch(str(g)) or g in done:
                continue
            if key is None:
                if g not in self.unknown:
                    self.unknown.append(g)
                    changed = True
                continue
            self.gifts.setdefault(key, []).append(g)
            done.add(g)
            if g in self.unknown:
                self.unknown.remove(g)
            changed = True
        if changed:
            self._touch()
        return changed

    def add_before_first_floor(self, ids) -> bool:
        """아직 어느 층도 들어가지 않은 판(층 미상, 고른 팩 없음)에서 획득한 기프트 = 가호로 더 얻은 기프트. 1층 기프트로 넣는다.
        (시작 선택 기프트는 시작 관측까지만 기록하고, 선택 화면에서 읽은 것은 따로 적지 않는다)"""
        if self.current:
            return False
        done = self._assigned()
        new = [g for g in sorted(ids) if _GIFT_RE.fullmatch(str(g)) and g not in done]
        if not new:
            return False
        self.gifts.setdefault(1, []).extend(new)
        self.unknown = [g for g in self.unknown if g not in new]
        self._touch()
        return True

    def infer_unknown(self) -> bool:
        """층 미상 기프트 중 팩 고유 기프트는, 그 팩이 적힌 층이 딱 하나일 때 그 층으로 옮긴다."""
        if self.owner_lookup is None or not self.unknown:
            return False
        moved = False
        for g in list(self.unknown):
            owners = self.owner_lookup(g)
            if not owners:
                continue
            floors = [f for f, r in self.current.items() if r.id in owners or r.name in owners]
            if len(floors) == 1 and g not in self._assigned():
                self.gifts.setdefault(floors[0], []).append(g)
                self.unknown.remove(g)
                moved = True
        return moved

    def note_owned(self, ids) -> bool:
        """보유 기프트 목록에서 읽은 것. 어느 층에서 먹었는지 모르는 것은 '층 미상'에 둔다."""
        done = self._assigned()
        changed = False
        for g in sorted(ids):
            if _GIFT_RE.fullmatch(str(g)) and g not in done and g not in self.unknown:
                self.unknown.append(g)
                changed = True
        if self.infer_unknown():
            changed = True
        if changed:
            self._touch()
        return changed

    def set_floor_gifts(self, floor: int, ids) -> None:
        """직접 고친 기프트 목록으로 그 층을 통째로 바꾼다 (다른 층/층 미상에 있던 같은 기프트는 옮겨 온다)."""
        if not PICK_KEY <= floor <= MAX_FLOOR:
            return
        ids = [g for i, g in enumerate(ids) if _GIFT_RE.fullmatch(str(g)) and g not in list(ids)[:i]][:40]
        for f in list(self.gifts):
            if f != floor:
                self.gifts[f] = [g for g in self.gifts[f] if g not in ids]
                if not self.gifts[f]:
                    del self.gifts[f]
        self.unknown = [g for g in self.unknown if g not in ids]
        if ids:
            self.gifts[floor] = list(ids)
        else:
            self.gifts.pop(floor, None)
        self._touch()

    def see_start_gifts(self, key: int, ids) -> bool:
        """시작 관측(0) / 시작 선택(-1) 화면에서 읽은 기프트. 화면에서 고른 게 바뀌면 그대로 따라가되,
        읽다 만 프레임 때문에 줄어드는 건 막는다 (같은 결과를 두 번 연속 읽었을 때만 줄인다)."""
        if key not in (START_KEY, PICK_KEY) or getattr(self, "_start_manual", False):
            return False
        new = [g for g in sorted(set(ids)) if _GIFT_RE.fullmatch(str(g))][:10]
        if not new:
            return False
        cur = list(self.gifts.get(key, []))
        last = getattr(self, "_start_seen", {}).get(key)
        self._start_seen = {**getattr(self, "_start_seen", {}), key: new}
        if sorted(cur) == new:
            return False
        if len(new) < len(cur) and last != new:
            return False  # 한 번만 적게 읽힘: 다음 프레임에서도 같으면 반영
        self.set_floor_gifts(key, new)
        return True

    def confirm_start_pick(self, ids) -> int:
        """시작 선택 화면에서 '선택'으로 확정된 기프트를 시작 선택(PICK_KEY)에 적는다 (최대 3개).
        - 이미 다른 층·시작 관측에 적힌 기프트는 넣지 않는다 (중복 기록 방지).
        - 같은 판에서 다시 확정돼도 이미 적힌 것은 그대로 두고 새로 읽힌 것만 덧붙인다 (덜 읽힌 프레임 때문에 줄지 않는다).
        - 사용자가 시작 목록을 직접 고쳤으면(_start_manual) 건드리지 않는다."""
        if getattr(self, "_start_manual", False):
            return 0
        self.last_moved = 0
        cur = list(self.gifts.get(PICK_KEY, []))
        # 확정 전에 일반 획득으로 1층(또는 층 미상)에 먼저 적힌 것은 시작 선택으로 옮긴다. 다른 층(2층~) 기록은 건드리지 않는다
        first = self.gifts.get(1, [])
        elsewhere = {g for f, gl in self.gifts.items() if f not in (PICK_KEY, 1) for g in gl}
        add, moved = [], []
        for g in ids:
            g = str(g)
            if not _GIFT_RE.fullmatch(g) or g in cur or g in elsewhere or g in add:
                continue
            add.append(g)
            if g in first:
                moved.append(g)
        add = add[: max(0, MAX_START_PICK - len(cur))]
        if not add:
            return 0
        moved = [g for g in moved if g in add]
        if moved:
            self.gifts[1] = [g for g in first if g not in moved]
            if not self.gifts[1]:
                self.gifts.pop(1)
        self.last_moved = len(moved)
        self.gifts[PICK_KEY] = cur + add
        self.unknown = [g for g in self.unknown if g not in add]
        self._touch()
        return len(add)  # 새로 적은 개수

    def remove_gifts(self, ids) -> bool:
        """어느 층(시작 선택 제외)에 적혔든 이 기프트들을 기록에서 뺀다. 마지막 라운드만 남길 때 앞 라운드 기록을 되돌리는 데 쓴다."""
        ids, changed = set(ids), False
        for f in [f for f in self.gifts if f != PICK_KEY]:
            kept = [g for g in self.gifts[f] if g not in ids]
            if len(kept) != len(self.gifts[f]):
                changed = True
                if kept:
                    self.gifts[f] = kept
                else:
                    self.gifts.pop(f)
        n = len(self.unknown)
        self.unknown = [g for g in self.unknown if g not in ids]
        if changed or len(self.unknown) != n:
            self._touch()
            return True
        return False

    def reset_start_pick(self) -> bool:
        """시작 선택 기프트 고르기가 처음부터 다시 시작됐을 때, 앞 줄에서 적은 시작 선택을 비운다 (직접 고친 목록은 건드리지 않는다)."""
        if getattr(self, "_start_manual", False) or not self.gifts.get(PICK_KEY):
            return False
        self.gifts.pop(PICK_KEY, None)
        self._touch()
        return True

    def start_group(self) -> List[str]:
        """시작 선택 기프트: 시작 선택 화면에서 고른 것 + 별빛으로 관측한 것 (한 줄로 합쳐 보여 준다)."""
        obs = list(self.gifts.get(START_KEY, []))
        return obs + [g for g in self.gifts.get(PICK_KEY, []) if g not in obs]  # 관측 -> 시작 선택 순서

    def set_start_group(self, ids) -> None:
        """합쳐 보여 준 시작 선택 기프트를 직접 고쳤을 때 저장한다. 원래 관측이던 것은 관측에, 나머지는 선택에 둔다."""
        ids = [g for i, g in enumerate(ids) if _GIFT_RE.fullmatch(str(g)) and g not in list(ids)[:i]][:40]
        self._start_manual = True  # 직접 고친 시작 기프트는 화면 인식(3칸)이 다시 3개로 덮어쓰지 않게 한다
        was_obs = set(self.gifts.get(START_KEY, []))
        self.set_floor_gifts(PICK_KEY, [g for g in ids if g not in was_obs])
        self.set_floor_gifts(START_KEY, [g for g in ids if g in was_obs])

    def set_floor_pack(self, floor: int, ref: Optional[PackRef]) -> None:
        """빠진 층의 팩을 직접 적는다 (None 이면 그 층 기록을 지운다). 한 팩은 한 층에만 둘 수 있다."""
        if not 1 <= floor <= MAX_FLOOR:
            return
        if ref is None:
            self.current.pop(floor, None)
        else:
            for f, r in list(self.current.items()):
                if r.id == ref.id and f != floor:
                    del self.current[f]
            self.current[floor] = ref
            self._votes.pop(ref.id, None)
        self.infer_unknown()
        self._touch()

    def set_blessing(self, floor: int, text: str) -> None:
        text = (text or "").strip()[:MAX_BLESSING]
        if not 1 <= floor <= MAX_FLOOR:
            return
        if text:
            self.blessings[floor] = text
        else:
            self.blessings.pop(floor, None)
        self._touch()

    def set_floor_seconds(self, floor: int, seconds: Optional[float]) -> None:
        """그 층에 걸린 시간을 직접 고친다. 다음 층 들어온 시각(또는 끝 시각)에서 거꾸로 맞춘다."""
        if seconds is None or seconds <= 0 or not 1 <= floor <= MAX_FLOOR:
            self.times.pop(floor, None)
        else:
            nxt = self._next_time(floor, self.times, self.ended)
            if nxt is None:
                return  # 기준이 되는 다음 시각이 없다 (진행 중인 마지막 층)
            self.times[floor] = nxt - float(seconds)
        self._touch()

    @property
    def party_dir(self) -> Path:
        return self.path.parent / "identities"

    def save_party(self, images) -> bool:
        """편성 화면에서 잘라 낸 인격 그림을 새 판의 것으로 저장한다. 앞 판이 아직 안 넘어갔으면 먼저 지난 판으로 넘긴다."""
        if not images:
            return False
        if self.current:
            self.archive()
        stamp = time.time_ns() // 1_000_000
        names = []
        try:
            self.party_dir.mkdir(parents=True, exist_ok=True)
            for i, im in enumerate(images[:12]):
                name = f"party_{stamp}_{i:02d}.png"
                im.save(self.party_dir / name)
                names.append(name)
        except OSError:
            return False
        self.party = names
        self.party_names, self.party_manual = [], []
        self.run_blessings = []
        self._touch()
        self._prune_party_files()
        return True

    def set_run_blessings(self, levels, new_run: bool = False) -> None:
        """시작 가호 10개의 단계를 적는다. new_run 이면 앞 판이 아직 안 넘어갔을 때 먼저 지난 판으로 넘긴다."""
        lv = [min(max(int(v), 0), 2) for v in list(levels)[:10]]
        if len(lv) != 10:
            return
        if new_run and self.current:
            self.archive()
        self.run_blessings = lv
        self._touch()

    def set_party_names(self, names, manual: Optional[int] = None) -> None:
        """인격 이름 12칸을 적는다. manual=칸 번호면 그 칸을 직접 고른 것으로 표시한다.
        화면에서 자동으로 읽은 이름(manual=None)은 직접 고른 칸을 덮어쓰지 않는다."""
        names = [str(x).strip()[:60] for x in list(names)[:12]]
        names += [""] * (12 - len(names))
        if manual is not None and 0 <= manual < 12:
            if manual not in self.party_manual:
                self.party_manual = sorted([*self.party_manual, manual])
        else:
            cur = list(self.party_names) + [""] * 12
            for i in self.party_manual:
                names[i] = cur[i]
        self.party_names = names if any(names) else []
        if not self.party_names:
            self.party_manual = []
        self._touch()

    def _prune_party_files(self) -> None:
        keep = set(self.party)
        for h in self.history:
            keep.update(h.get("party", []))
        try:
            for f in self.party_dir.glob("party_*.png"):
                if f.name not in keep:
                    f.unlink()
        except OSError:
            pass

    def mark_end(self, t: Optional[float] = None) -> None:
        """탐사 완료 화면이 나오면 그 시각을 이번 판의 끝으로 적는다."""
        if self.current and not self.ended:
            self.ended = t or time.time()
            self._touch()

    @staticmethod
    def _next_time(floor: int, times: Dict[int, float], ended: float) -> Optional[float]:
        later = [t for f, t in times.items() if f > floor]
        if later:
            return min(later)
        return ended or None

    def floor_seconds(self, which: int = 0) -> Dict[int, Optional[float]]:
        """층마다 걸린 시간(초). 모르면 None. 이번 판의 마지막 층은 아직 끝나지 않았으면 지금까지의 시간."""
        d = self.detail(which)
        out: Dict[int, Optional[float]] = {}
        for f in sorted(d["packs"]):
            start = d["times"].get(f)
            if start is None:
                out[f] = None
                continue
            nxt = self._next_time(f, d["times"], d["end"])
            if nxt is None and which == 0:
                nxt = time.time()  # 진행 중
            out[f] = max(nxt - start, 0.0) if nxt is not None else None
        return out

    def detail(self, which: int = 0) -> dict:
        """which 0 = 이번 판, 1.. = 지난 판. {'packs','times','gifts','blessings','unknown','end'} (모두 읽기용 사본)"""
        if which == 0:
            return {"packs": dict(self.current), "times": dict(self.times),
                    "gifts": {f: list(g) for f, g in self.gifts.items()}, "blessings": dict(self.blessings),
                    "unknown": list(self.unknown), "end": self.ended, "party": list(self.party),
                    "pnames": list(self.party_names), "pm": list(self.party_manual), "bl": list(self.run_blessings)}
        idx = len(self.history) - which
        if not 0 <= idx < len(self.history):
            return {"packs": {}, "times": {}, "gifts": {}, "blessings": {}, "unknown": [], "end": 0.0, "party": [], "pnames": [], "pm": [], "bl": []}
        h = self.history[idx]
        det = self._parse_detail(h)
        det["packs"] = self._parse(h["packs"])
        return det

    # ---------- 보여주기 / 덱으로 ----------
    def route(self, which: int = 0) -> Dict[int, PackRef]:
        """which 0 = 이번 판, 1 = 가장 최근 지난 판, 2 = 그 전 …"""
        if which == 0:
            return dict(self.current)
        idx = len(self.history) - which
        return self._parse(self.history[idx]["packs"]) if 0 <= idx < len(self.history) else {}

    def label(self, which: int) -> str:
        if which == 0:
            return f"이번 판 ({len(self.current)}개)"
        idx = len(self.history) - which
        if not 0 <= idx < len(self.history):
            return ""
        h = self.history[idx]
        when = time.strftime("%m/%d %H:%M", time.localtime(h["at"]))
        return f"지난 판 {which} {when} ({len(h['packs'])}개)"

    def labels(self) -> List[str]:
        return [self.label(i) for i in range(len(self.history) + 1)]

    @staticmethod
    def to_deck(route: Dict[int, PackRef], name: str) -> Tuple[PackList, str]:
        """기록을 덱 규칙에 맞춰 덱으로 바꾼다. (덱, 안내 문구)

        덱은 한 줄 리스트라서 앞 4개가 1~4층이다. 1~4층 중 빈 층이 있으면 그 앞까지만 담고,
        5~10층은 1~4층이 모두 있을 때만, 11층 이후는 5~10층 6개가 모두 있을 때만 담는다.
        """
        packs: List[PackRef] = []
        for f in range(1, D.ORDERED + 1):
            if f not in route:
                break
            packs.append(route[f])
        note = ""
        if len(packs) == D.ORDERED:
            mid = [route[f] for f in range(D.ORDERED + 1, D.MID_END + 1) if f in route]
            packs += mid
            if len(mid) == D.MID_SLOTS:
                packs += [route[f] for f in range(D.MID_END + 1, MAX_FLOOR + 1) if f in route]
            elif any(f > D.MID_END for f in route):
                note = "5~10층 기록이 빠져 있어서 11층 이후 팩은 덱에 담지 못했어요"
        else:
            skipped = [f for f in route if f > len(packs) + 1 or f > D.ORDERED]
            if route and skipped:
                note = f"{len(packs) + 1}층 기록이 빠져 있어서 그 뒤 팩은 덱에 담지 못했어요"
        uniq, seen = [], set()
        for r in packs:
            if r.id not in seen:
                seen.add(r.id)
                uniq.append(r)
        return PackList(name[:D.MAX_LIST_NAME], uniq), note
