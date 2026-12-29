"""인격 레벨링 계산기 창. 계산은 levelup.py. 입력이 바뀌면 잠깐(0.15초) 기다렸다가 다시 계산한다 (계산 자체는 아주 빠르다)."""
from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

from . import levelup as L
from . import screenfit
from .theme import BG, FONT, GOLD, MUTED, PANEL, PANEL2, TEXT, LimButton, apply_titlebar
from .widgets import PillSelect, Segmented

BAR_BG = "#2a2622"


def _num(s, hi=10 ** 9) -> Optional[int]:
    s = str(s).replace(",", "").strip()
    if s == "":
        return 0
    if not s.isdigit():
        return None
    return min(hi, int(s))


class LevelUpWindow:
    def __init__(self, parent: tk.Misc, scale: float = 1.0, on_close: Optional[Callable[[], None]] = None):
        self.on_close = on_close
        s = max(0.8, float(scale))
        self.f = (FONT, max(9, round(10 * s)))
        win = tk.Toplevel(parent)
        self.win = win
        win.title("인격 레벨링 계산기")
        apply_titlebar(win)
        win.configure(bg=BG)
        w, h = screenfit.clamp_size(win, round(560 * s), round(720 * s))
        win.geometry(f"{w}x{h}")
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.columnconfigure(0, weight=1)
        self._job = None
        self._row = 0
        self.pills: list = []
        self.cur = tk.StringVar(value="1")
        self.tgt = tk.StringVar(value="65")
        self.exp = tk.StringVar(value="0")
        self.mode = tk.StringVar(value="waste")
        self.own = [tk.StringVar(value="0") for _ in L.TICKETS]
        self.head = tk.StringVar()
        self.lines = tk.StringVar()

        self._section("인격 레벨")
        r = self._line()
        r.columnconfigure((0, 1), weight=1, uniform="lv")
        levels = [str(i) for i in range(1, L.MAX_LEVEL + 1)]
        for col, (label, var) in enumerate((("현재 레벨", self.cur), ("목표 레벨", self.tgt))):
            tk.Label(r, text=label, bg=BG, fg=MUTED, font=self.f, anchor="w").grid(row=0, column=col, sticky="w", padx=(0, 10))
            self.pills.append(PillSelect(r, var, levels, lambda v: f"Lv. {v}", width=200, height=round(38 * s), font=self.f,
                                         on_change=self.compute))
            self.pills[-1].grid(row=1, column=col, sticky="ew", padx=(0, 10), pady=(2, 4))
        r = self._line()
        self._small(r, "현재 레벨에서 이미 쌓인 경험치 (누적 아님)")
        self._ent(r, self.exp, 8)

        self._section("보유 인격 학습 티켓")
        for (name, exp), v in zip(reversed(L.TICKETS), reversed(self.own)):
            r = self._line()
            self._small(r, f"티켓 {name} (경험치 {exp:,})")
            self._ent(r, v, 9)

        self._section("최적화 방식")
        r = self._line()
        Segmented(r, [(label, key) for key, label in L.MODES], self.mode, self.schedule).pack(side="left")

        r = self._line()
        LimButton(r, "초기화", self.reset).pack(side="left", pady=(8, 0))

        self._section("결과")
        self.bar = tk.Canvas(win, height=round(14 * s), bg=BAR_BG, highlightthickness=0)
        self.bar.grid(row=self._next(), column=0, sticky="ew", padx=16, pady=(0, 6))
        tk.Label(win, textvariable=self.head, bg=BG, fg=GOLD, font=(FONT, self.f[1] + 3, "bold"), anchor="w", justify="left",
                 wraplength=round(520 * s)).grid(row=self._next(), column=0, sticky="ew", padx=16)
        tk.Label(win, textvariable=self.lines, bg=BG, fg=TEXT, font=self.f, anchor="nw", justify="left",
                 wraplength=round(520 * s)).grid(row=self._next(), column=0, sticky="ew", padx=16, pady=(2, 10))
        for v in (self.cur, self.tgt, self.exp, *self.own):
            v.trace_add("write", lambda *_: self.schedule())
        self.compute()

    # ---- 도우미 ----
    def _next(self) -> int:
        self._row += 1
        return self._row

    def _section(self, text: str) -> None:
        tk.Label(self.win, text=text, bg=BG, fg=GOLD, font=(FONT, self.f[1] + 1, "bold"), anchor="w").grid(
            row=self._next(), column=0, sticky="ew", padx=16, pady=(12, 2))

    def _line(self) -> tk.Frame:
        fr = tk.Frame(self.win, bg=BG)
        fr.grid(row=self._next(), column=0, sticky="ew", padx=16, pady=2)
        return fr

    def _small(self, master, text: str) -> None:
        tk.Label(master, text=text, bg=BG, fg=MUTED, font=self.f).pack(side="left", padx=(0, 6))

    def _ent(self, master, var, width: int) -> None:
        tk.Entry(master, textvariable=var, width=width, bg=PANEL2, fg=TEXT, insertbackground=GOLD, relief="flat",
                 highlightthickness=1, highlightbackground=PANEL, font=self.f, justify="right").pack(side="left", padx=(0, 10))

    # ---- 계산 ----
    def schedule(self) -> None:
        if self._job is not None:
            self.win.after_cancel(self._job)
        self._job = self.win.after(150, self.compute)

    def reset(self) -> None:
        for v, d in ((self.cur, "1"), (self.tgt, "65"), (self.exp, "0"), *((o, "0") for o in self.own)):
            v.set(d)
        self.mode.set("waste")
        self.compute()

    def _draw_bar(self, frac: float) -> None:
        self.bar.update_idletasks()
        w, h = max(1, self.bar.winfo_width()), max(1, self.bar.winfo_height())
        self.bar.delete("all")
        self.bar.create_rectangle(0, 0, round(w * max(0.0, min(1.0, frac))), h, fill="#C9A227", width=0)

    def compute(self) -> None:
        self._job = None
        cur, tgt, exp = _num(self.cur.get(), 999), _num(self.tgt.get(), 999), _num(self.exp.get())
        own = [_num(v.get()) for v in self.own]
        if None in own or None in (cur, tgt, exp):
            self.head.set("")
            self.lines.set("레벨, 경험치, 티켓 수량은 0 이상의 정수로 입력해 주세요.")
            self._draw_bar(0)
            return
        try:
            need = L.required_exp(cur, tgt, exp)
        except L.InputError as e:
            self.head.set("")
            self.lines.set(str(e))
            self._draw_bar(0)
            return
        c = L.best_combo(need, own, self.mode.get())
        owned_total = c.owned_exp
        self._draw_bar(1.0 if need == 0 else owned_total / need)
        self.head.set("목표 레벨 달성 가능" if c.ok else "보유 티켓으로는 부족합니다")
        out = [f"{cur}레벨 → {tgt}레벨, 필요 경험치 {need:,}", f"보유 티켓 총 경험치 {owned_total:,}"
               + (f" (충족률 {min(999, owned_total * 100 // need)}%)" if need else "")]
        if c.total_used:
            out.append("추천 사용: " + "  ".join(f"{n} {u:,}장" for (n, _e), u in reversed(list(zip(L.TICKETS, c.use))) if u))
            out.append("사용 후 남은 수량: " + "  ".join(f"{n} {r:,}장" for (n, _e), r in reversed(list(zip(L.TICKETS, c.left)))))
        out.append(f"사용 티켓 {c.total_used:,}장, 투입 경험치 {c.gained:,}")
        out.append(f"초과 경험치 {c.excess:,}" if c.ok else f"부족한 경험치 {c.shortage:,}")
        if need:
            out.append("등급 하나만 쓴다면: " + ", ".join(f"{s.tier} {s.count:,}장" for s in L.single_tier_counts(need)))
        self.lines.set("\n".join(out))

    def alive(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        if self._job is not None:
            try:
                self.win.after_cancel(self._job)
            except tk.TclError:
                pass
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self.on_close:
            self.on_close()
