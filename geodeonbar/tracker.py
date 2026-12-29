"""한 판(1~15층) 상태 유지 + 오버레이 표시/숨김 결정. 원본 OverlayCaptureService.processLatestFrame 의 로직 분리."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import FrozenSet, Optional

from .analyzer import DetectionResult
from .repository import Pack, PackRepository


@dataclass(frozen=True)
class RunState:
    floor: Optional[int] = None
    pack_id: Optional[str] = None
    acquired: FrozenSet[str] = field(default_factory=frozenset)


@dataclass
class Action:
    kind: str  # "show" | "hide"
    pack: Optional[Pack] = None
    acquired: FrozenSet[str] = frozenset()
    empty_message: bool = False  # True 면 '고유에깊 없음' 표시
    floor: Optional[int] = None  # 지금 층 (덱 추천 테두리 판단에 쓴다)


class RunTracker:
    HIDE_AFTER_NON_MAP_FRAMES = 2

    def __init__(self, repo: PackRepository):
        self.repo = repo
        self.state = RunState()
        self.non_map_frames = 0
        self.visible = False
        self._packs_seen: set = set()  # 이번 판에서 본 팩 (새 팩 = 다음 층이라고 짐작하는 데 쓴다)
        self._pend: tuple = (None, 0)  # 같은 팩인데 다른 층으로 읽힌 값과 연속 횟수 (층 글자 오독 걸러내기)
        self._left_map = False  # 맵을 벗어난 적이 있나 (전투·이벤트 등). 층 짐작은 맵을 벗어났다 돌아온 뒤에만 한다
        self._dirty = False  # 맵이 아닌 프레임(획득 팝업 등)에서 바뀐 상태가 아직 화면에 반영되지 않음

    def reset(self) -> Action:
        self.state = RunState()
        self._packs_seen = set()
        self.non_map_frames = 0
        self.visible = False
        self._left_map = False
        self._pend = (None, 0)
        self._dirty = False
        return Action("hide")

    def force_hide(self) -> Optional[Action]:
        """게임 창이 사라졌을 때(최소화/종료) 즉시 숨김."""
        self.non_map_frames = 0
        if self.visible:
            self.visible = False
            return Action("hide")
        return None

    def current_show_action(self) -> Action:
        pack = self.repo.get_pack_by_id(self.state.pack_id)
        return Action("show", pack, self.state.acquired, empty_message=pack is None, floor=self.state.floor)

    def status_text(self) -> str:
        pack = self.repo.get_pack_by_id(self.state.pack_id)
        floor = self.state.floor if self.state.floor is not None else "?"
        name = pack.pack_name if pack else "고유 기프트 없음"
        return f"{floor}층 · {name} (보유 {len(self.state.acquired)}개)"

    def step(self, result: DetectionResult) -> Optional[Action]:
        changed = False
        if result.newly_acquired:
            merged = self.state.acquired | frozenset(result.newly_acquired)
            if merged != self.state.acquired:
                self.state = replace(self.state, acquired=merged)
                changed = True

        keep = result.is_dungeon_map or result.is_shop_or_rest
        if keep:
            self.non_map_frames = 0
            if (result.is_dungeon_map and result.pack_id is not None and result.pack_id == self.state.pack_id
                    and self.state.floor is not None and result.floor is not None and result.floor != self.state.floor):
                # 팩은 한 판에서 한 층에만 나온다. 팩이 그대로인데 층 숫자만 바뀌어 읽히면 어두운 글자를 잘못 읽은 것일 수 있어
                # (1층을 2·3·6층으로 읽음), 같은 값이 연속 3번 읽힐 때만 받아들인다.
                pf, pn = self._pend
                pn = pn + 1 if pf == result.floor else 1
                self._pend = (result.floor, pn)
                if pn < 3:
                    result = replace(result, floor=self.state.floor)
                else:
                    self._pend = (None, 0)
            elif result.is_dungeon_map:
                self._pend = (None, 0)
            if result.is_dungeon_map and (
                result.pack_id != self.state.pack_id
                or (result.floor is not None and result.floor != self.state.floor)
            ):
                floor = result.floor if result.floor is not None else self.state.floor
                # 층 글자는 깜빡여서 못 읽을 때가 있다. 팩이 처음 보는 팩으로 바뀌었는데 층을 못 읽었으면 다음 층으로 짐작한다
                # (나중에 층이 읽히면 그 값으로 바로잡힌다)
                # 같은 맵 화면 안에서 팩 이름이 번갈아 읽히는 것(후보 팩들·글자 흔들림)은 층이 올라간 게 아니다: 맵을 벗어난 뒤에만 짐작한다
                if (result.floor is None and floor is not None and result.pack_id and self._left_map
                        and result.pack_id != self.state.pack_id and result.pack_id not in self._packs_seen):
                    floor = min(floor + 1, 15) if self.state.pack_id is not None else floor
                self._left_map = False
                if result.pack_id:
                    self._packs_seen.add(result.pack_id)
                self.state = replace(self.state, floor=floor, pack_id=result.pack_id)
                changed = True
        else:
            self.non_map_frames += 1
            if self.non_map_frames >= self.HIDE_AFTER_NON_MAP_FRAMES:
                self._left_map = True

        if not keep and changed:
            self._dirty = True

        if keep:
            if changed or self._dirty or not self.visible:
                self._dirty = False
                self.visible = True
                return self.current_show_action()
        elif self.non_map_frames >= self.HIDE_AFTER_NON_MAP_FRAMES and self.visible:
            self.visible = False
            return Action("hide")
        return None
