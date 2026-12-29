"""정가 계산기와 인격 레벨링 계산기가 같이 쓰는 화면 부품 (둥근 카드, 진행 막대, 색, 스크롤 바탕, 선택 단추 줄)."""
from __future__ import annotations

import math
import tkinter as tk
from typing import Callable, List, Optional

from .theme import FONT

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


class CalcScroll:
    """창 전체를 감싸는 세로 스크롤 바탕. 내용은 .root 에 넣는다 (마우스 휠 / 오른쪽 막대)."""

    def __init__(self, win: tk.Misc):
        self.win = win
        self.cv = tk.Canvas(win, bg=WIN_BG, highlightthickness=0, bd=0)
        self.sb = tk.Scrollbar(win, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=self.sb.set)
        self.cv.pack(side="left", fill="both", expand=True)
        self.root = tk.Frame(self.cv, bg=WIN_BG)
        self._rw = self.cv.create_window(0, 0, window=self.root, anchor="nw")
        self.on_width: Optional[Callable[[int], None]] = None
        self.root.bind("<Configure>", lambda _e: self.sync())
        self.cv.bind("<Configure>", self._cfg)
        win.bind("<MouseWheel>", self._wheel)
        win.bind("<Button-4>", lambda e: self.cv.yview_scroll(-2, "units") if self.scrollable() else None)
        win.bind("<Button-5>", lambda e: self.cv.yview_scroll(2, "units") if self.scrollable() else None)

    def _cfg(self, e) -> None:
        self.cv.itemconfigure(self._rw, width=e.width)
        if self.on_width:
            self.on_width(e.width)
        self.sync()

    def scrollable(self) -> bool:
        return self.root.winfo_reqheight() > self.cv.winfo_height() + 1

    def sync(self) -> None:
        self.cv.configure(scrollregion=(0, 0, self.root.winfo_reqwidth(), self.root.winfo_reqheight()))
        if self.scrollable():
            self.sb.pack(side="right", fill="y")
        else:
            self.sb.pack_forget()
            self.cv.yview_moveto(0)

    def _wheel(self, e) -> None:
        if self.scrollable() and e.widget.winfo_class() not in ("Listbox",) and not getattr(e.widget, "wheel_owner", False):
            self.cv.yview_scroll(-1 if e.delta > 0 else 1, "units")


class ChoiceRow(tk.Frame):
    """같은 너비의 선택 카드 줄 (선택된 카드만 금색 테두리 + 반투명 골드 배경)."""

    def __init__(self, master, options, variable: tk.StringVar, command: Optional[Callable[[], None]] = None,
                 font=None, bg=WIN_BG, pad=8, small: Optional[dict] = None, colors: Optional[dict] = None):
        super().__init__(master, bg=bg)
        self.colors = colors or {}
        self.var, self.command = variable, command
        self.cards = {}
        for col, (label, val) in enumerate(options):
            self.columnconfigure(col, weight=1, uniform="ch")
            c = RoundCard(self, radius=10, pad=pad, bg=bg, on_click=lambda v=val: self.choose(v))
            c.grid(row=0, column=col, sticky="ew", padx=(0, 5) if col < len(options) - 1 else 0)
            lb = tk.Label(c.body, text=label, fg=TXT, bg=CARD, font=font, cursor="hand2")
            lb.pack()
            lb.bind("<Button-1>", lambda _e, v=val: self.choose(v))
            c.configure(cursor="hand2")
            self.cards[val] = c
        variable.trace_add("write", lambda *_: self.paint())
        self.paint()

    def choose(self, val: str) -> None:
        self.var.set(val)
        if self.command:
            self.command()

    def paint(self) -> None:
        for v, c in self.cards.items():
            on = v == self.var.get()
            c.restyle(SEL_FILL if on else CARD, GOLD if on else CARD_LINE)
            for w in c.body.winfo_children():
                w.configure(fg=self.colors.get(v) or (GOLD if on else TXT))


class ActionButton(tk.Canvas):
    """둥근 단추 (글자만, 장식 아이콘 없음). accent 면 금색 글자 + 금색 테두리."""

    def __init__(self, master, text: str, command: Callable[[], None], font=None, accent: bool = False, bg=CARD, height: int = 38):
        super().__init__(master, height=height, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.text, self.command, self.font, self.accent, self.hh, self._hover = text, command, font, accent, height, False
        self.bind("<Configure>", lambda _e: self.draw())
        self.bind("<Button-1>", lambda _e: self.command())
        self.bind("<Enter>", lambda _e: self._h(True))
        self.bind("<Leave>", lambda _e: self._h(False))
        self.wheel_owner = False

    def _h(self, on: bool) -> None:
        self._hover = on
        self.draw()

    def draw(self) -> None:
        self.delete("all")
        w, h = self.winfo_width(), self.hh
        if w < 6:
            return
        line = GOLD if (self.accent or self._hover) else CARD_LINE
        self.create_polygon(_round_pts(w - 1, h - 1, 9), fill="#332a1e" if self._hover else "#272119", outline=line, width=1)
        self.create_text(w / 2, h / 2, text=self.text, fill=GOLD if self.accent else TXT, font=self.font)
