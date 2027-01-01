"""시작 선택 확인 카드: 거던바 창 안에 끼워 넣는 작은 패널 (별도 창이 아니라서 게임 포커스를 뺏지 않는다)."""
from __future__ import annotations

import tkinter as tk
from typing import Callable, List, Sequence, Tuple

from .theme import PANEL, GOLD, TEXT, Check, LimButton


class PickCard(tk.Frame):
    """읽은 시작 선택 기프트를 보여 주고, 체크를 풀어 빼거나 통째로 무시할 수 있다.
    items: [(gift_id, 이름)]. on_ok(체크된 id 목록) / on_skip()."""

    def __init__(self, master, items: Sequence[Tuple[str, str]], note: str, on_ok: Callable[[List[str]], None],
                 on_skip: Callable[[], None]) -> None:
        super().__init__(master, bg=PANEL)
        self.items = list(items)
        self.vars = [tk.BooleanVar(value=True) for _ in self.items]
        tk.Label(self, text="시작 선택 기프트를 기록할까요?", bg=PANEL, fg=GOLD, anchor="w").pack(fill="x")
        tk.Label(self, text=note, bg=PANEL, fg=TEXT, anchor="w", justify="left", wraplength=300).pack(fill="x")
        self.checks = []
        for (gid, name), v in zip(self.items, self.vars):
            c = Check(self, text=name or gid, variable=v)
            c.pack(anchor="w")
            self.checks.append(c)
        row = tk.Frame(self, bg=PANEL)
        row.pack(fill="x", pady=(4, 0))
        self.ok_btn = LimButton(row, "기록", lambda: on_ok(self.selected()), accent=True, primary=True)
        self.ok_btn.pack(side="left", padx=(0, 6))
        self.skip_btn = LimButton(row, "무시", on_skip)
        self.skip_btn.pack(side="left")

    def selected(self) -> List[str]:
        return [gid for (gid, _n), v in zip(self.items, self.vars) if v.get()]
