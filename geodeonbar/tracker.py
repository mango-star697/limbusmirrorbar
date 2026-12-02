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


class RunTracker:
    HIDE_AFTER_NON_MAP_FRAMES = 2

    def __init__(self, repo: PackRepository):
        self.repo = repo
        self.state = RunState()
        self.non_map_frames = 0
        self.visible = False
        self._dirty = False  # 맵이 아닌 프레임(획득 팝업 등)에서 바뀐 상태가 아직 화면에 반영되지 않음

    def reset(self) -> Action:
        self.state = RunState()
        self.non_map_frames = 0
        self.visible = False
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
        return Action("show", pack, self.state.acquired, empty_message=pack is None)

    def status_text(self) -> str:
        pack = self.repo.get_pack_by_id(self.state.pack_id)
        floor = self.state.floor if self.state.floor is not None else "?"
        name = pack.pack_name if pack else "고유에깊 없음"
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
            if result.is_dungeon_map and (
                result.pack_id != self.state.pack_id
                or (result.floor is not None and result.floor != self.state.floor)
            ):
                self.state = replace(
                    self.state,
                    floor=result.floor if result.floor is not None else self.state.floor,
                    pack_id=result.pack_id,
                )
                changed = True
        else:
            self.non_map_frames += 1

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
