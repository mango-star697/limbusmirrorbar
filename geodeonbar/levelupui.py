"""인격 레벨링 계산기 창 (지피티 시안: 둥근 카드, 금색 선, 티켓 카드 2x2, 최적화 방식 3칸, 육성 비용 분석).
계산은 levelup.py. 입력이 바뀌면 잠깐(0.15초) 기다렸다가 다시 계산한다 (계산 자체는 아주 빠르다)."""
from __future__ import annotations

import math
import tkinter as tk
from typing import Callable, List, Optional

from . import levelup as L
from . import screenfit
from .theme import FONT, apply_titlebar
from .widgets import PillSelect

WIN_BG = "#14110e"
CARD = "#1d1913"
CARD_LINE = "#4d3f22"
INNER = "#120f0c"
GOLD = "#e0b94f"
GOLD_LINE = "#8c7436"
TXT = "#ece6d8"
SUB = "#a79d86"
OK = "#8fbf8a"
BAD = "#d9826a"
TRACK = "#2e2a24"
SEL_FILL = "#4a3a20"
TIER_COLOR = {"I": "#a3a8ad", "II": "#86a08c", "III": "#a98fd6", "IV": "#e0b94f"}
MODE_GLYPH = {"waste": "◎", "count": "☰", "keep": "◈"}
MODE_SHORT = {"waste": "낭비 최소화", "count": "수량 최소화", "keep": "고등급 보존"}


def _num(s, hi=10 ** 9) -> Optional[int]:
    s = str(s).replace(",", "").strip()
    if s == "":
        return 0
    if not s.isdigit():
        return None
    return min(hi, int(s))


def _round_pts(w: float, h: float, r: float) -> List[float]:
    r = min(r, h / 2, w / 2)
    pts: List[float] = []
    for cx, cy, a0 in ((w - r, r, -90), (w - r, h - r, 0), (r, h - r, 90), (r, r, 180)):
        for k in range(0, 91, 15):
            t = math.radians(a0 + k)
            pts += [cx + r * math.cos(t), cy + r * math.sin(t)]
    return pts


class RoundCard(tk.Canvas):
    """둥근 모서리 카드. 내용은 .body 에 넣는다."""

    def __init__(self, master, fill=CARD, line=CARD_LINE, radius=12, pad=14, bg=WIN_BG, on_click: Optional[Callable] = None):
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, height=10)
        self.fill, self.line, self.radius, self.pad = fill, line, radius, pad
        self.body = tk.Frame(self, bg=fill)
        self._win = self.create_window(pad, pad, window=self.body, anchor="nw")
        self.bind("<Configure>", lambda e: self._redraw(e.width, e.height))
        self.body.bind("<Configure>", lambda _e: self._fit())
        self.after(30, self._poll)
        if on_click:
            for w in (self, self.body):
                w.bind("<Button-1>", lambda _e: on_click())

    def _poll(self) -> None:
        """안쪽 칸의 요청 높이가 바뀌면 카드 높이를 맞춘다 (Configure 알림이 안 오는 경우가 있어서 가끔 확인한다)."""
        try:
            self._fit()
            self.after(120, self._poll)
        except tk.TclError:
            pass

    def _fit(self) -> None:
        h = self.body.winfo_reqheight() + 2 * self.pad
        if int(self.cget("height")) != h:
            self.configure(height=h)

    def restyle(self, fill=None, line=None) -> None:
        self.fill, self.line = fill or self.fill, line or self.line
        self.body.configure(bg=self.fill)
        for w in self.body.winfo_children():
            try:
                w.configure(bg=self.fill)
            except tk.TclError:
                pass
        self._redraw(self.winfo_width(), self.winfo_height())

    def _redraw(self, w: int, h: int) -> None:
        if w < 4 or h < 4:
            return
        self.delete("bg")
        pts = _round_pts(w - 1, h - 1, self.radius)
        self.create_polygon(pts, fill=self.fill, outline=self.line, width=1, tags="bg")
        self.tag_lower("bg")
        self.itemconfigure(self._win, width=max(1, w - 2 * self.pad))


class Bar(tk.Canvas):
    def __init__(self, master, height=8, bg=CARD, color=GOLD):
        super().__init__(master, height=height, bg=bg, highlightthickness=0, bd=0)
        self.color, self.frac, self.hh = color, 0.0, height
        self.bind("<Configure>", lambda _e: self.set(self.frac))

    def set(self, frac: float) -> None:
        self.frac = max(0.0, min(1.0, frac))
        self.delete("all")
        w, h = self.winfo_width(), self.hh
        if w < 4:
            return
        r = h / 2
        self.create_line(r, r, w - r, r, width=h, capstyle="round", fill=TRACK)
        if self.frac > 0:
            self.create_line(r, r, max(r, r + (w - 2 * r) * self.frac), r, width=h, capstyle="round", fill=self.color)


def ticket_icon(master, tier: str, bg=CARD, size=40) -> tk.Canvas:
    c = tk.Canvas(master, width=size, height=round(size * 0.72), bg=bg, highlightthickness=0, bd=0)
    col = TIER_COLOR.get(tier, SUB)
    w, h = size, round(size * 0.72)
    n = 4
    c.create_polygon(3, 5 + n, 3 + n, 5, w - 3 - n, 5, w - 3, 5 + n, w - 3, h - 5 - n, w - 3 - n, h - 5, 3 + n, h - 5, 3, h - 5 - n,
                     outline=col, fill="", width=2)
    c.create_text(w / 2, h / 2, text=tier, fill=col, font=(FONT, max(7, size // 5), "bold"))
    return c


class LevelUpWindow:
    def __init__(self, parent: tk.Misc, scale: float = 1.0, on_close: Optional[Callable[[], None]] = None):
        self.on_close = on_close
        s = max(0.8, float(scale))
        self.s = s
        fs = max(9, round(10 * s))
        self.f = (FONT, fs)
        self.fb = (FONT, fs, "bold")
        self.fh = (FONT, fs + 1, "bold")
        win = tk.Toplevel(parent)
        self.win = win
        win.title("인격 레벨링 계산기")
        apply_titlebar(win)
        win.configure(bg=WIN_BG)
        w, h = screenfit.clamp_size(win, round(680 * s), round(900 * s))
        win.geometry(f"{w}x{h}")
        win.minsize(round(520 * s), 360)
        win.protocol("WM_DELETE_WINDOW", self.close)
        self._job = None
        self.pills: list = []
        self.cur = tk.StringVar(value="1")
        self.tgt = tk.StringVar(value="65")
        self.exp = tk.StringVar(value="0")
        self.mode = tk.StringVar(value="waste")
        self.own = [tk.StringVar(value="0") for _ in L.TICKETS]
        self.head = tk.StringVar()   # 요약 (달성 가능 여부)
        self.lines = tk.StringVar()  # 요약 (글로 된 전체 결과 / 오류 안내)

        # 스크롤 되는 바탕
        self.cv = tk.Canvas(win, bg=WIN_BG, highlightthickness=0, bd=0)
        self.sb = tk.Scrollbar(win, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=self.sb.set)
        self.cv.pack(side="left", fill="both", expand=True)
        self.root = tk.Frame(self.cv, bg=WIN_BG)
        self._rw = self.cv.create_window(0, 0, window=self.root, anchor="nw")
        self.root.bind("<Configure>", lambda _e: self._sync_scroll())
        self.cv.bind("<Configure>", lambda e: (self.cv.itemconfigure(self._rw, width=e.width), self._sync_scroll()))
        win.bind("<MouseWheel>", self._wheel)
        win.bind("<Button-4>", lambda e: self.cv.yview_scroll(-2, "units") if self._scrollable() else None)
        win.bind("<Button-5>", lambda e: self.cv.yview_scroll(2, "units") if self._scrollable() else None)
        self.root.columnconfigure(0, weight=1)
        self._row = 0
        self._build()
        for v in (self.cur, self.tgt, self.exp, *self.own):
            v.trace_add("write", lambda *_: self.schedule())
        self.compute()

    # ---- 스크롤 ----
    def _scrollable(self) -> bool:
        return self.root.winfo_reqheight() > self.cv.winfo_height() + 1

    def _sync_scroll(self) -> None:
        self.cv.configure(scrollregion=(0, 0, self.root.winfo_reqwidth(), self.root.winfo_reqheight()))
        if self._scrollable():
            self.sb.pack(side="right", fill="y")
        else:
            self.sb.pack_forget()
            self.cv.yview_moveto(0)

    def _wheel(self, e) -> None:
        if self._scrollable() and not isinstance(e.widget, PillSelect):
            self.cv.yview_scroll(-1 if e.delta > 0 else 1, "units")

    # ---- 화면 만들기 ----
    def _next(self) -> int:
        self._row += 1
        return self._row

    def _grid(self, w, pad=(18, 0), sticky="ew") -> None:
        w.grid(row=self._next(), column=0, sticky=sticky, padx=18, pady=pad)

    def _label(self, master, text="", fg=TXT, font=None, var=None, bg=None, **kw) -> tk.Label:
        return tk.Label(master, text=text, textvariable=var, fg=fg, bg=bg or master.cget("bg"), font=font or self.f, **kw)

    def _divider(self, pad=(14, 4)) -> None:
        d = tk.Frame(self.root, bg=GOLD_LINE, height=1)
        d.grid(row=self._next(), column=0, sticky="ew", padx=18, pady=pad)

    def _title(self, text: str, right_var=None):
        fr = tk.Frame(self.root, bg=WIN_BG)
        self._grid(fr, pad=(16, 6))
        self._label(fr, text, GOLD, self.fh).pack(side="left")
        if right_var is not None:
            lb = self._label(fr, var=right_var, fg=OK, font=(FONT, self.f[1] - 1))
            lb.pack(side="right")
            return lb
        return None

    def _build(self) -> None:
        s = self.s
        # 머리글
        hd = tk.Frame(self.root, bg=WIN_BG)
        self._grid(hd, pad=(16, 0))
        ic = tk.Canvas(hd, width=28, height=28, bg=WIN_BG, highlightthickness=0)
        ic.pack(side="left", padx=(0, 10))
        ic.create_polygon(_round_pts(27, 27, 6), outline=GOLD, fill="", width=1)
        ic.create_rectangle(8, 7, 20, 20, outline=GOLD)
        ic.create_text(14, 13, text="▤", fill=GOLD, font=(FONT, 8))
        tf = tk.Frame(hd, bg=WIN_BG)
        tf.pack(side="left")
        self._label(tf, "인격 레벨링 계산기", TXT, (FONT, self.f[1] + 3, "bold")).pack(anchor="w")
        self._label(tf, "IDENTITY EXPERIENCE CALCULATOR", SUB, (FONT, max(7, self.f[1] - 3))).pack(anchor="w")
        rs = self._label(hd, "↺", SUB, (FONT, self.f[1] + 4))
        rs.pack(side="right")
        rs.configure(cursor="hand2")
        rs.bind("<Button-1>", lambda _e: self.reset())
        rs.bind("<Enter>", lambda _e: rs.configure(fg=GOLD))
        rs.bind("<Leave>", lambda _e: rs.configure(fg=SUB))
        self._divider(pad=(12, 8))

        # 레벨 카드
        card = RoundCard(self.root)
        self._grid(card, pad=(0, 0))
        b = card.body
        b.columnconfigure((0, 1), weight=1, uniform="lv")
        levels = [str(i) for i in range(1, L.MAX_LEVEL + 1)]
        for col, (label, var) in enumerate((("현재 인격 레벨", self.cur), ("목표 인격 레벨", self.tgt))):
            self._label(b, label, SUB).grid(row=0, column=col, sticky="w", padx=(0, 10))
            p = PillSelect(b, var, levels, lambda v: f"Lv. {v}", width=200, height=round(44 * s), font=self.fh, on_change=self.compute,
                           bg=CARD, fill=INNER, line=CARD_LINE, fg=TXT, accent=GOLD)
            p.grid(row=1, column=col, sticky="ew", padx=(0, 10 if col == 0 else 0), pady=(4, 10))
            self.pills.append(p)
        er = tk.Frame(b, bg=CARD)
        er.grid(row=2, column=0, columnspan=2, sticky="ew")
        self._label(er, "현재 레벨 경험치", SUB).pack(side="left")
        self.exp_max = tk.StringVar(value="/ 0 EXP")
        self._label(er, var=self.exp_max, fg=GOLD).pack(side="right")
        self.exp_entry = tk.Entry(er, textvariable=self.exp, width=7, bg=CARD, fg=GOLD, insertbackground=GOLD, relief="flat", bd=0,
                                  highlightthickness=0, font=self.f, justify="right")
        self.exp_entry.pack(side="right")
        self.exp_bar = Bar(b, bg=CARD)
        self.exp_bar.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(8, 0))

        # 티켓 카드 2x2 (IV III / II I)
        self._title("보유 인격 학습 티켓")
        grid = tk.Frame(self.root, bg=WIN_BG)
        self._grid(grid, pad=(0, 0))
        grid.columnconfigure((0, 1), weight=1, uniform="tk")
        order = list(reversed(range(len(L.TICKETS))))
        for pos, i in enumerate(order):
            name, exp = L.TICKETS[i]
            c = RoundCard(grid, bg=WIN_BG)
            c.grid(row=pos // 2, column=pos % 2, sticky="ew", padx=(0, 5) if pos % 2 == 0 else (5, 0), pady=4)
            cb = c.body
            top = tk.Frame(cb, bg=CARD)
            top.pack(fill="x")
            ticket_icon(top, name).pack(side="left", padx=(0, 8))
            tx = tk.Frame(top, bg=CARD)
            tx.pack(side="left")
            self._label(tx, f"티켓 {name}", TIER_COLOR.get(name, SUB), self.f).pack(anchor="w")
            self._label(tx, f"{exp:,} EXP", SUB, (FONT, self.f[1] - 1)).pack(anchor="w")
            st = RoundCard(cb, fill=INNER, line=INNER, radius=8, pad=6, bg=CARD)
            st.pack(fill="x", pady=(8, 0))
            sb = st.body
            sb.columnconfigure(1, weight=1)
            mk = lambda t, d, i=i: self._stepper_btn(sb, t, lambda: self._bump(i, d))
            mk("−", -1).grid(row=0, column=0)
            e = tk.Entry(sb, textvariable=self.own[i], bg=INNER, fg=TXT, insertbackground=GOLD, relief="flat", bd=0, highlightthickness=0,
                         font=self.fb, justify="center", width=8)
            e.grid(row=0, column=1, sticky="ew")
            e.bind("<MouseWheel>", lambda ev, i=i: (self._bump(i, 1 if ev.delta > 0 else -1), "break")[1])
            mk("+", 1).grid(row=0, column=2)

        # 최적화 방식
        self._title("최적화 방식")
        mf = tk.Frame(self.root, bg=WIN_BG)
        self._grid(mf, pad=(0, 0))
        mf.columnconfigure((0, 1, 2), weight=1, uniform="md")
        self.mode_cards = {}
        for col, (key, _label) in enumerate(L.MODES):
            c = RoundCard(mf, radius=10, pad=10, bg=WIN_BG, on_click=lambda k=key: self._set_mode(k))
            c.grid(row=0, column=col, sticky="ew", padx=(0, 5) if col < 2 else (0, 0))
            self._label(c.body, MODE_GLYPH[key], GOLD, (FONT, self.f[1] + 2)).pack()
            self._label(c.body, MODE_SHORT[key], TXT, (FONT, self.f[1] - 1)).pack()
            for w in c.body.winfo_children():
                w.bind("<Button-1>", lambda _e, k=key: self._set_mode(k))
                w.configure(cursor="hand2")
            c.configure(cursor="hand2")
            self.mode_cards[key] = c
        self._divider(pad=(18, 0))

        # 결과
        self.status = tk.StringVar()
        self.status_lb = self._title("육성 비용 분석", self.status)
        rc = RoundCard(self.root, fill="#221c12", line=GOLD_LINE, radius=12)
        self._grid(rc, pad=(0, 0))
        rb = rc.body
        self._label(rb, "목표 레벨까지 필요한 경험치", TXT).pack(anchor="w")
        self.need_var = tk.StringVar()
        nr = tk.Frame(rb, bg="#221c12")
        nr.pack(anchor="w", pady=(6, 6))
        self._label(nr, var=self.need_var, fg=GOLD, font=(FONT, self.f[1] + 8, "bold"), bg="#221c12").pack(side="left")
        self._label(nr, " EXP", SUB, bg="#221c12").pack(side="left", anchor="s", pady=4)
        self.need_bar = Bar(rb, bg="#221c12", height=9)
        self.need_bar.pack(fill="x")
        fr = tk.Frame(rb, bg="#221c12")
        fr.pack(fill="x", pady=(8, 0))
        self.own_var, self.pct_var = tk.StringVar(), tk.StringVar()
        self._label(fr, var=self.own_var, fg=TXT, bg="#221c12").pack(side="left")
        self._label(fr, var=self.pct_var, fg=GOLD, font=(FONT, self.f[1] - 1), bg="#221c12").pack(side="right")

        self._title("추천 티켓 조합")
        self.combo_box = tk.Frame(self.root, bg=WIN_BG)
        self._grid(self.combo_box, pad=(0, 0))
        self.sum_box = tk.Frame(self.root, bg=WIN_BG)
        self._grid(self.sum_box, pad=(10, 0))
        self.sum_vars = [tk.StringVar() for _ in range(3)]
        self.sum_labels = []
        self.sum_box.columnconfigure((0, 1, 2), weight=1, uniform="sm")
        self.sum_titles = [tk.StringVar(value=t) for t in ("사용 티켓", "투입 경험치", "초과 경험치")]
        for col in range(3):
            f = tk.Frame(self.sum_box, bg=WIN_BG)
            f.grid(row=0, column=col, sticky="w")
            self._label(f, var=self.sum_titles[col], fg=TXT).pack(anchor="w")
            lb = self._label(f, var=self.sum_vars[col], fg=TXT, font=(FONT, self.f[1] + 3, "bold"))
            lb.pack(anchor="w", pady=(4, 0))
            self.sum_labels.append(lb)
        self.err = tk.StringVar()
        self.err_lb = self._label(self.root, var=self.err, fg=BAD, wraplength=round(560 * s), justify="left")
        self.err_lb.grid(row=self._next(), column=0, sticky="w", padx=18, pady=(8, 0))
        self._divider(pad=(14, 8))
        self._label(self.root, "단일 등급 사용 시 필요 수량", SUB).grid(row=self._next(), column=0, sticky="w", padx=18)
        sg = tk.Frame(self.root, bg=WIN_BG)
        self._grid(sg, pad=(6, 18))
        sg.columnconfigure(tuple(range(len(L.TICKETS))), weight=1, uniform="sg")
        self.single_vars = []
        for col, (name, _e) in enumerate(L.TICKETS):
            c = RoundCard(sg, fill=CARD, line=CARD, radius=8, pad=8, bg=WIN_BG)
            c.grid(row=0, column=col, sticky="ew", padx=(0, 4) if col < len(L.TICKETS) - 1 else 0)
            self._label(c.body, f"티켓 {name}", TXT, (FONT, self.f[1] - 1)).pack()
            v = tk.StringVar()
            self._label(c.body, var=v, fg=TXT, font=self.fb).pack(pady=(2, 0))
            self.single_vars.append(v)

    def _stepper_btn(self, master, text: str, cmd) -> tk.Label:
        lb = tk.Label(master, text=text, fg=SUB, bg=INNER, font=(FONT, self.f[1] + 2), width=3, cursor="hand2")
        lb.bind("<Button-1>", lambda _e: cmd())
        lb.bind("<Enter>", lambda _e: lb.configure(fg=GOLD))
        lb.bind("<Leave>", lambda _e: lb.configure(fg=SUB))
        return lb

    def _bump(self, i: int, d: int) -> None:
        n = _num(self.own[i].get())
        self.own[i].set(str(max(0, (n or 0) + d)))

    def _set_mode(self, key: str) -> None:
        self.mode.set(key)
        self._paint_modes()
        self.compute()

    def _paint_modes(self) -> None:
        for k, c in self.mode_cards.items():
            on = k == self.mode.get()
            c.restyle(SEL_FILL if on else CARD, GOLD if on else CARD_LINE)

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

    def _fail(self, msg: str) -> None:
        self.head.set("")
        self.lines.set(msg)
        self.err.set(msg)
        self.status.set("")
        self.need_var.set("-")
        self.own_var.set("")
        self.pct_var.set("")
        self.need_bar.set(0)
        self._fill_combo([])
        for v in self.sum_vars + self.single_vars:
            v.set("")

    def _fill_combo(self, items) -> None:
        for w in self.combo_box.winfo_children():
            w.destroy()
        for col in range(4):
            self.combo_box.columnconfigure(col, weight=1 if col < len(items) else 0, uniform="cb")
        for col, (name, use, left) in enumerate(items):
            c = RoundCard(self.combo_box, bg=WIN_BG)
            c.grid(row=0, column=col, sticky="ew", padx=(0, 6) if col < len(items) - 1 else 0)
            self._label(c.body, f"학습 티켓 {name}", TXT).pack(anchor="w")
            self._label(c.body, f"{use:,}장", TIER_COLOR.get(name, GOLD), (FONT, self.f[1] + 4, "bold")).pack(anchor="w", pady=(6, 6))
            self._label(c.body, f"잔여 {left:,}장", TXT).pack(anchor="w")

    def compute(self) -> None:
        self._job = None
        self._paint_modes()
        cur, tgt, exp = _num(self.cur.get(), 999), _num(self.tgt.get(), 999), _num(self.exp.get())
        own = [_num(v.get()) for v in self.own]
        mx = L.EXP_PER_LEVEL.get(cur or 0)
        self.exp_max.set(f"/ {mx:,} EXP" if mx else "/ - EXP")
        self.exp_bar.set((exp or 0) / mx if mx else 0)
        if None in own or None in (cur, tgt, exp):
            self._fail("레벨, 경험치, 티켓 수량은 0 이상의 정수로 입력해 주세요.")
            return
        try:
            need = L.required_exp(cur, tgt, exp)
        except L.InputError as e:
            self._fail(str(e))
            return
        self.err.set("")
        c = L.best_combo(need, own, self.mode.get())
        frac = (c.owned_exp / need) if need else 1.0
        self.need_var.set(f"{need:,}")
        self.need_bar.set(frac)
        self.own_var.set(f"보유 EXP {c.owned_exp:,}")
        self.pct_var.set(f"{c.owned_exp * 100 / need:,.1f}%" if need else "")
        self.head.set("목표 레벨 달성 가능" if c.ok else "보유 티켓으로는 부족합니다")
        self.status.set("✓ 목표 달성 가능" if c.ok else "! 보유 티켓 부족")
        self.status_lb.configure(fg=OK if c.ok else BAD)
        used = [(n, u, left) for (n, _e), u, left in zip(L.TICKETS, c.use, c.left) if u]
        self._fill_combo(list(reversed(used)))
        self.sum_vars[0].set(f"{c.total_used:,}장")
        self.sum_vars[1].set(f"{c.gained:,}")
        if c.ok:
            self.sum_titles[2].set("초과 경험치")
            self.sum_vars[2].set(f"+{c.excess:,}")
            self.sum_labels[2].configure(fg=GOLD)
        else:
            self.sum_titles[2].set("부족한 경험치")
            self.sum_vars[2].set(f"{c.shortage:,}")
            self.sum_labels[2].configure(fg=BAD)
        singles = L.single_tier_counts(need)
        for v, sg in zip(self.single_vars, singles):
            v.set(f"{sg.count:,}장" if need else "0장")
        out = [f"{cur}레벨 → {tgt}레벨, 필요 경험치 {need:,}", f"보유 티켓 총 경험치 {c.owned_exp:,}"]
        if c.total_used:
            out.append("추천 사용: " + "  ".join(f"{n} {u:,}장" for n, u, _l in reversed(used)))
            out.append("사용 후 남은 수량: " + "  ".join(f"{n} {r:,}장" for (n, _e), r in reversed(list(zip(L.TICKETS, c.left)))))
        out.append(f"사용 티켓 {c.total_used:,}장, 투입 경험치 {c.gained:,}")
        out.append(f"초과 경험치 {c.excess:,}" if c.ok else f"부족한 경험치 {c.shortage:,}")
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
