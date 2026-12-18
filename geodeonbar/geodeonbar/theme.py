"""설정 창 테마: 림버스 컴퍼니 느낌 (검은 바탕 + 탄/골드 선 + 붉은 포인트).

로고나 게임 이미지는 쓰지 않고 색, 선, 각진 모양만으로 분위기를 낸다.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

BG = "#0d0d10"
PANEL = "#17171c"
PANEL2 = "#201f26"
HOVER = "#2c2a22"
EDGE = "#3b3428"
TAN = "#806f50"
GOLD = "#e2b13c"
RED = "#ff3b30"
TEXT = "#e6ddd0"
MUTED = "#9a907f"
FONT = "Malgun Gothic"


def setup_style(root: tk.Tk) -> ttk.Style:
    root.configure(bg=BG)
    s = ttk.Style(root)
    try:
        s.theme_use("clam")
    except tk.TclError:
        pass
    s.configure(
        ".", background=BG, foreground=TEXT, fieldbackground=PANEL, bordercolor=EDGE,
        lightcolor=BG, darkcolor=BG, focuscolor=BG, troughcolor=PANEL2,
    )
    s.configure("TFrame", background=BG)
    s.configure("TCombobox", fieldbackground=PANEL2, background=PANEL2, foreground=TEXT, arrowcolor=GOLD,
                bordercolor=EDGE, lightcolor=PANEL2, darkcolor=PANEL2, selectbackground=PANEL2, selectforeground=TEXT)
    s.map("TCombobox", fieldbackground=[("readonly", PANEL2)], foreground=[("readonly", TEXT)],
          selectbackground=[("readonly", PANEL2)], selectforeground=[("readonly", TEXT)])
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", GOLD)
    root.option_add("*TCombobox*Listbox.selectForeground", "#101010")
    s.configure("TLabel", background=BG, foreground=TEXT)
    s.configure("Muted.TLabel", background=BG, foreground=MUTED)
    s.configure("Section.TLabel", background=BG, foreground=GOLD)
    s.configure("Card.TLabel", background=PANEL, foreground=TEXT)
    s.configure("CardMuted.TLabel", background=PANEL, foreground=MUTED)
    s.configure("Horizontal.TScale", background=TAN, troughcolor=PANEL2, bordercolor=EDGE, lightcolor=TAN, darkcolor=TAN)
    s.map("Horizontal.TScale", background=[("active", GOLD), ("pressed", GOLD)])
    s.configure(
        "Vertical.TScrollbar", background=TAN, troughcolor=PANEL2, bordercolor=EDGE, arrowcolor=TEXT,
        lightcolor=TAN, darkcolor=TAN,
    )
    s.map("Vertical.TScrollbar", background=[("active", GOLD)])
    for name in ("TRadiobutton", "TCheckbutton"):
        s.configure(
            name, background=BG, foreground=TEXT, indicatorbackground=PANEL2, indicatorforeground=BG,
            indicatorcolor=PANEL2, bordercolor=TAN, indicatormargin=(2, 2, 8, 2),
        )
        s.map(
            name,
            background=[("active", BG)],
            foreground=[("active", GOLD)],
            indicatorbackground=[("selected", GOLD), ("active", HOVER)],
            indicatorcolor=[("selected", GOLD), ("active", HOVER)],
        )
    return s


class LimButton(tk.Button):
    """각진 평평한 버튼. 마우스를 올리면 골드 테두리."""

    def __init__(self, master, text: str, command, accent: bool = False):
        self._accent = accent
        super().__init__(
            master, text=text, command=command,
            bg=PANEL2, fg=GOLD if accent else TEXT,
            activebackground=GOLD, activeforeground="#101010",
            relief="flat", bd=0, highlightthickness=1,
            highlightbackground=GOLD if accent else EDGE, highlightcolor=GOLD,
            cursor="hand2", padx=10, pady=7,
        )
        self.bind("<Enter>", lambda _e: self.configure(bg=HOVER, highlightbackground=GOLD))
        self.bind("<Leave>", lambda _e: self.configure(bg=PANEL2, highlightbackground=GOLD if self._accent else EDGE))


def _icon_image(name: str, size: int, color: str):
    """▶ ⏸ ■ ↺ 모양을 그림으로 그린다 (글꼴에 이 기호가 없는 PC 에서도 똑같이 보이게)."""
    from PIL import Image, ImageDraw, ImageTk

    k = 8  # 크게 그려서 줄이면 모서리가 매끈하다
    S = size * k
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = color
    if name == "play":
        d.polygon([(S * 0.22, S * 0.12), (S * 0.22, S * 0.88), (S * 0.86, S * 0.5)], fill=c)
    elif name == "pause":
        d.rectangle([S * 0.18, S * 0.14, S * 0.40, S * 0.86], fill=c)
        d.rectangle([S * 0.60, S * 0.14, S * 0.82, S * 0.86], fill=c)
    elif name == "stop":
        d.rectangle([S * 0.17, S * 0.17, S * 0.83, S * 0.83], fill=c)
    else:  # reset: 둥근 화살표 (시계 반대 방향)
        w = max(2, round(S * 0.14))
        d.arc([S * 0.14, S * 0.14, S * 0.86, S * 0.86], start=-60, end=250, fill=c, width=w)
        d.polygon([(S * 0.05, S * 0.36), (S * 0.45, S * 0.34), (S * 0.22, S * 0.66)], fill=c)
    return ImageTk.PhotoImage(im.resize((size, size), Image.LANCZOS))


class IconButton(LimButton):
    """글자 대신 ▶ ⏸ ■ ↺ 그림이 들어가는 버튼. 마우스를 올리면 설명이 뜬다."""

    def __init__(self, master, icon: str, command, tip: str, accent: bool = False):
        super().__init__(master, "", command, accent=accent)
        self.icon, self.tip, self._size = icon, tip, 14
        self._photo = None
        self._tipwin = None
        self.set_icon(icon)
        self.bind("<Enter>", self._enter, add="+")
        self.bind("<Leave>", self._leave, add="+")
        self.bind("<ButtonPress>", self._leave, add="+")

    def set_icon(self, icon: str, tip: str = "") -> None:
        self.icon = icon
        if tip:
            self.tip = tip
        self._photo = _icon_image(icon, self._size, GOLD if self._accent else TEXT)
        self.configure(image=self._photo, text="")

    def set_size(self, size: int) -> None:
        self._size = max(10, int(size))
        self.set_icon(self.icon)

    def _enter(self, _e) -> None:
        if self._tipwin is not None or not self.tip:
            return
        w = tk.Toplevel(self)
        w.wm_overrideredirect(True)
        try:
            w.attributes("-topmost", True)
        except tk.TclError:
            pass
        tk.Label(w, text=self.tip, bg=PANEL2, fg=TEXT, bd=0, highlightthickness=1,
                 highlightbackground=GOLD, padx=6, pady=2).pack()
        w.update_idletasks()
        x = self.winfo_rootx() + self.winfo_width() // 2 - w.winfo_width() // 2
        w.wm_geometry(f"+{max(0, x)}+{self.winfo_rooty() + self.winfo_height() + 4}")
        self._tipwin = w

    def _leave(self, _e=None) -> None:
        if self._tipwin is not None:
            self._tipwin.destroy()
            self._tipwin = None

    def destroy(self) -> None:
        self._leave()
        super().destroy()


class Header(tk.Canvas):
    """제목 줄: 붉은/골드 사선 블록 + 제목 + 버전 + 아래 골드 선과 해칭."""

    def __init__(self, master, title: str, version: str):
        super().__init__(master, bg=BG, highlightthickness=0, bd=0)
        self.title_text, self.version_text = title, version
        self.title_font = None
        self.small_font = None
        self.min_width = 380
        self.bind("<Configure>", lambda _e: self.redraw())

    def refresh(self, title_font, small_font, min_width: int) -> None:
        self.title_font, self.small_font, self.min_width = title_font, small_font, min_width
        h = int(title_font.metrics("linespace") * 1.45) + 8
        self.configure(height=h, width=min_width)
        self.redraw()

    def redraw(self) -> None:
        if self.title_font is None:
            return
        self.delete("all")
        w = max(self.winfo_width(), self.min_width)
        h = int(self["height"])
        top, bot = 6, h - 8
        # 사선 블록 (붉은색 + 골드)
        self.create_polygon(10, top, 22, top, 14, bot, 2, bot, fill=RED, outline="")
        self.create_polygon(27, top, 33, top, 25, bot, 19, bot, fill=GOLD, outline="")
        self.create_text(44, (top + bot) / 2, text=self.title_text, anchor="w", fill=TEXT, font=self.title_font)
        self.create_text(w - 4, (top + bot) / 2, text=self.version_text, anchor="e", fill=MUTED, font=self.small_font)
        # 아래 선: 골드 실선 + 오른쪽 사선 해칭
        y = h - 3
        self.create_line(0, y, w, y, fill=TAN)
        self.create_line(0, y, 90, y, fill=GOLD, width=2)
        x = w - 70
        while x < w - 6:
            self.create_line(x, y + 2, x + 8, y - 5, fill=TAN)
            x += 7


def section(parent, text: str, row: int, columnspan: int = 2, pady=(12, 4)) -> None:
    """◆ 제목 + 가는 선."""
    f = ttk.Frame(parent)
    f.grid(row=row, column=0, columnspan=columnspan, sticky="ew", pady=pady)
    ttk.Label(f, text="◆ " + text, style="Section.TLabel").pack(side="left")
    line = tk.Frame(f, bg=EDGE, height=1)
    line.pack(side="left", fill="x", expand=True, padx=(8, 0), pady=(2, 0))


def card(parent) -> tk.Frame:
    """상태 표시용 테두리 있는 카드 (왼쪽에 골드 막대)."""
    outer = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=EDGE, bd=0)
    tk.Frame(outer, bg=GOLD, width=3).pack(side="left", fill="y")
    inner = tk.Frame(outer, bg=PANEL)
    inner.pack(side="left", fill="both", expand=True, padx=10, pady=8)
    outer.inner = inner  # type: ignore[attr-defined]
    return outer
