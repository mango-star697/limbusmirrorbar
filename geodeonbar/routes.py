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
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import decks as D
from .sharecode import MAX_PACK_NAME, PackList, PackRef

MAX_HISTORY = 10
MAX_FLOOR = D.MAX_FLOOR
STALE_SECONDS = 3 * 3600  # 이보다 오래 전에 마지막으로 적은 이번 판 기록은 예전 판으로 본다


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

    def load(self) -> None:
        self.current, self.history = {}, []
        self.updated, self._stale_check = 0.0, False
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.current = self._parse(raw.get("current"))
            self.updated = float(raw.get("t", 0) or 0)
            self._stale_check = bool(self.current)
            for h in raw.get("history", [])[-MAX_HISTORY:]:
                packs = self._parse(h.get("packs"))
                if packs:
                    self.history.append({"at": float(h.get("at", 0)), "packs": self._dump(packs)})
        except (OSError, ValueError, AttributeError, TypeError):
            self.current, self.history = {}, []
            self.updated, self._stale_check = 0.0, False

    @staticmethod
    def _dump(route: Dict[int, PackRef]) -> list:
        return [[f, r.id, r.name] for f, r in sorted(route.items())]

    def save(self) -> None:
        data = {"v": 1, "t": self.updated, "current": self._dump(self.current), "history": self.history[-MAX_HISTORY:]}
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
        for f, r in list(self.current.items()):
            if r.id == pack_id and f != floor:
                del self.current[f]  # 더 많이 읽힌 층으로 옮긴다
                changed = True
        old = self.current.get(floor)
        if old is not None and old.id != pack_id:
            if votes[floor] < self._votes.get(old.id, {}).get(floor, 0):
                return changed
        if old is None or old.id != pack_id:
            self.current[floor] = PackRef(pack_id, (name or pack_id)[:MAX_PACK_NAME])
            changed = True
        if changed:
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
        self.history.append({"at": time.time(), "packs": self._dump(self.current)})
        self.history = self.history[-MAX_HISTORY:]
        self.current = {}
        self._votes = {}
        self.save()
        return True

    def clear_current(self) -> None:
        self.current = {}
        self._votes = {}
        self.save()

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
        return f"지난 판 {which} · {when} ({len(h['packs'])}개)"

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
