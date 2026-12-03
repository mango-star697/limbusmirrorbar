"""한 판에서 층마다 어떤 팩이 나왔는지 기록한다 (팩 기록). 지난 판은 최근 10개까지 남긴다.

- 화면에서 읽은 '층'과 '팩'이 둘 다 있을 때만 기록한다. (층마다 팩 하나)
- 한 판에 같은 팩은 나오지 않으므로, 이미 다른 층에 적힌 팩은 다시 적지 않는다. (잘못 읽은 값 방지)
- 층이 거꾸로 가거나(예: 5층 -> 1층) 1층에서 새로 시작하면 새 판으로 보고 지난 판 목록으로 넘긴다.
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


class RouteLog:
    def __init__(self, path):
        self.path = Path(path)
        self.current: Dict[int, PackRef] = {}
        self.history: List[dict] = []  # {"at": 시각, "packs": [[층, id, 이름], ...]}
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
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.current = self._parse(raw.get("current"))
            for h in raw.get("history", [])[-MAX_HISTORY:]:
                packs = self._parse(h.get("packs"))
                if packs:
                    self.history.append({"at": float(h.get("at", 0)), "packs": self._dump(packs)})
        except (OSError, ValueError, AttributeError, TypeError):
            self.current, self.history = {}, []

    @staticmethod
    def _dump(route: Dict[int, PackRef]) -> list:
        return [[f, r.id, r.name] for f, r in sorted(route.items())]

    def save(self) -> None:
        data = {"v": 1, "current": self._dump(self.current), "history": self.history[-MAX_HISTORY:]}
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass

    # ---------- 기록 ----------
    def observe(self, floor: Optional[int], pack_id: Optional[str], name: str = "") -> bool:
        """화면에서 읽은 (층, 팩)을 적는다. 바뀐 게 있으면 True."""
        if floor is None or not pack_id or not 1 <= int(floor) <= MAX_FLOOR:
            return False
        floor = int(floor)
        if self.current:
            top = max(self.current)
            if floor < top or (floor == 1 and top > 1):
                self.archive()  # 새 판이 시작됐다
        for f, r in self.current.items():
            if r.id == pack_id and f != floor:
                return False  # 한 판에 같은 팩은 없다 -> 잘못 읽은 값
        old = self.current.get(floor)
        if old is not None and old.id == pack_id:
            return False
        self.current[floor] = PackRef(pack_id, (name or pack_id)[:MAX_PACK_NAME])
        self.save()
        return True

    def archive(self) -> bool:
        """지금 판을 지난 판 목록으로 넘기고 비운다."""
        if not self.current:
            return False
        self.history.append({"at": time.time(), "packs": self._dump(self.current)})
        self.history = self.history[-MAX_HISTORY:]
        self.current = {}
        self.save()
        return True

    def clear_current(self) -> None:
        self.current = {}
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
