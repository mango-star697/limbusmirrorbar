"""덱 메모의 '스킬 목표 설정' 창: 수감자마다 1·2·3스킬 목표 개수를 정한다 (모바일 v1.2.0 과 같은 규칙).

- 수감자 한 줄: [이름 (편성된 인격)]  1스킬 [-][ n ][+]  2스킬 [-][ n ][+]  3스킬 [-][ n ][+]  [지우기]
- 처음엔 '미설정'. [설정]을 누르면 게임 기본 3·2·1 로 시작한다. 0 은 정한 값이고, [지우기]만 미설정으로 되돌린다.
- 숫자 칸에 직접 입력하거나 -/+ 로 한 개씩 바꾼다. 합이 6 이 되어야 저장된다 (모바일 공유 코드가 합 6 만 담는다).
"""
from __future__ import annotations

import tkinter as tk
from typing import Callable, List, Optional, Sequence

from . import skilltargets as ST
from .theme import BG, GOLD, MUTED, PANEL2, RED, TEXT, LimButton, apply_titlebar


class SkillTargetDialog:
    def __init__(self, parent: tk.Misc, deck_name: str, rows: Sequence[int], persona: Sequence[str],
                 skills: Sequence[Optional[Sequence[int]]], on_save: Callable[[List[Optional[ST.Combo]]], None]):
        """rows: 보여 줄 수감자 번호(0~11), persona: 12칸 인격 이름(없으면 ""), skills: 지금 저장된 12칸 목표."""
        self.on_save = on_save
        self.rows = list(rows)
        self.initial = ST.clean(skills) or [None] * ST.COUNT
        win = tk.Toplevel(parent)
        self.win = win
        win.title("스킬 목표 설정")
        win.configure(bg=BG)
        win.transient(parent)
        win.resizable(False, False)
        try:
            apply_titlebar(win)
        except Exception:  # noqa: BLE001
            pass
        tk.Label(win, text=f"{deck_name} · 수감자별 스킬 목표", bg=BG, fg=TEXT, anchor="w").grid(row=0, column=0, sticky="w", padx=14, pady=(12, 0))
        tk.Label(win, text="1·2·3스킬 개수의 합이 6이 되어야 저장돼요. 정하지 않은 수감자는 미설정이에요.", bg=BG, fg=MUTED, anchor="w").grid(
            row=1, column=0, sticky="w", padx=14, pady=(2, 8))
        body = tk.Frame(win, bg=BG)
        body.grid(row=2, column=0, sticky="ew", padx=10)
        self.on: dict = {}
        self.vars: dict = {}
        self.cells: dict = {}  # i -> 그 줄의 위젯들
        for r, i in enumerate(self.rows):
            label = ST.SINNERS[i] + (f" ({persona[i]})" if i < len(persona) and persona[i] else "")
            tk.Label(body, text=label, bg=BG, fg=TEXT, anchor="w", width=22).grid(row=r, column=0, sticky="w", padx=4, pady=2)
            self.vars[i] = [tk.StringVar() for _ in range(3)]
            cur = self.initial[i] if i < len(self.initial) else None
            self.on[i] = cur is not None
            for k in range(3):
                self.vars[i][k].set(str(cur[k]) if cur else "")
                self.vars[i][k].trace_add("write", lambda *_a, i=i: self._sync(i))
            self.cells[i] = self._build_row(body, r, i)
            self._sync(i)
        foot = tk.Frame(win, bg=BG)
        foot.grid(row=3, column=0, sticky="ew", padx=14, pady=(10, 12))
        self.msg = tk.StringVar()
        tk.Label(foot, textvariable=self.msg, bg=BG, fg=RED, anchor="w").pack(side="left")
        self.save_btn = LimButton(foot, "저장", self._save, accent=True)
        self.save_btn.pack(side="right", padx=(6, 0))
        LimButton(foot, "취소", self.win.destroy).pack(side="right")
        win.bind("<Escape>", lambda _e: win.destroy())
        self._refresh_save()
        win.update_idletasks()
        try:
            x = parent.winfo_rootx() + max(0, (parent.winfo_width() - win.winfo_width()) // 2)
            y = parent.winfo_rooty() + 30
            win.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass
        win.focus_force()

    # ---------- 줄 만들기 ----------
    def _build_row(self, body: tk.Frame, r: int, i: int) -> dict:
        w: dict = {"unset": tk.Label(body, text="미설정", bg=BG, fg=MUTED, anchor="w")}
        w["unset"].grid(row=r, column=1, columnspan=12, sticky="w", padx=8)
        w["set"] = LimButton(body, "설정", lambda i=i: self._enable(i))
        w["set"].grid(row=r, column=13, sticky="e", padx=(8, 4))
        w["names"], w["minus"], w["entries"], w["plus"] = [], [], [], []
        vcmd = (self.win.register(self._only_digit), "%P")
        for k in range(3):
            c = 1 + k * 4  # 이름, -, 숫자 칸, +
            nm = tk.Label(body, text=f"{k + 1}스킬", bg=BG, fg=MUTED, anchor="e")
            mi = LimButton(body, "−", lambda i=i, k=k: self._step(i, k, -1))
            e = tk.Entry(body, textvariable=self.vars[i][k], width=2, justify="center", bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                         relief="flat", highlightthickness=1, highlightbackground=MUTED, highlightcolor=GOLD,
                         validate="key", validatecommand=vcmd)
            pl = LimButton(body, "+", lambda i=i, k=k: self._step(i, k, +1))
            nm.grid(row=r, column=c, sticky="e", padx=(8, 2))
            mi.grid(row=r, column=c + 1, padx=1)
            e.grid(row=r, column=c + 2, padx=1, ipady=2)
            pl.grid(row=r, column=c + 3, padx=1)
            for key, wd in (("names", nm), ("minus", mi), ("entries", e), ("plus", pl)):
                w[key].append(wd)
        return w

    # ---------- 동작 ----------
    @staticmethod
    def _only_digit(p: str) -> bool:
        return p == "" or (len(p) == 1 and p in "0123456")

    def _values(self, i: int) -> Optional[List[int]]:
        try:
            return [int(v.get()) for v in self.vars[i]]
        except ValueError:
            return None

    def _enable(self, i: int) -> None:
        self.on[i] = True
        for k, n in enumerate(ST.DEFAULT):
            self.vars[i][k].set(str(n))
        self._sync(i)

    def _clear(self, i: int) -> None:
        self.on[i] = False
        for v in self.vars[i]:
            v.set("")
        self._sync(i)

    def _step(self, i: int, k: int, d: int) -> None:
        vals = self._values(i) or [0, 0, 0]
        vals[k] = max(0, min(ST.TOTAL, vals[k] + d))
        self.vars[i][k].set(str(vals[k]))

    def _sync(self, i: int) -> None:
        """줄의 보임/활성 상태와 합계 표시를 맞춘다."""
        w = self.cells.get(i)
        if not w:
            return
        on = self.on[i]
        vals = self._values(i) if on else None
        for k in range(3):
            for key in ("names", "minus", "entries", "plus"):
                wd = w[key][k]
                (wd.grid if on else wd.grid_remove)()
        if on:
            w["unset"].grid_remove()
            w["set"].configure(text="지우기", command=lambda i=i: self._clear(i))
            total = sum(vals) if vals else None
            ok = vals is not None and total == ST.TOTAL
            for k in range(3):
                v = vals[k] if vals else 0
                w["minus"][k].configure(state="normal" if vals and v > 0 else "disabled")
                w["plus"][k].configure(state="normal" if vals and total < ST.TOTAL and v < ST.TOTAL else "disabled")
                w["entries"][k].configure(highlightbackground=MUTED if ok else RED)
        else:
            w["unset"].grid()
            w["set"].configure(text="설정", command=lambda i=i: self._enable(i))
        self._refresh_save()

    def _problem(self) -> str:
        for i in self.rows:
            if not self.on.get(i):
                continue
            vals = self._values(i)
            if vals is None:
                return f"{ST.SINNERS[i]}: 빈 칸이 있어요"
            if sum(vals) != ST.TOTAL:
                return f"{ST.SINNERS[i]}: 합이 {sum(vals)}이에요 (6이 되어야 해요)"
        return ""

    def _refresh_save(self) -> None:
        if not hasattr(self, "save_btn"):
            return
        p = self._problem()
        self.msg.set(p)
        self.save_btn.configure(state="disabled" if p else "normal")

    def result(self) -> List[Optional[ST.Combo]]:
        """저장될 12칸. 보이지 않은 수감자는 원래 값을 그대로 둔다."""
        out: List[Optional[ST.Combo]] = list(self.initial) + [None] * (ST.COUNT - len(self.initial))
        for i in self.rows:
            vals = self._values(i) if self.on[i] else None
            out[i] = tuple(vals) if vals is not None else None  # type: ignore[assignment]
        return out[: ST.COUNT]

    def _save(self) -> None:
        if self._problem():
            return
        self.on_save(self.result())
        self.win.destroy()
