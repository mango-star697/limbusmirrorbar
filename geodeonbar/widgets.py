"""메인 창에서 쓰는 작은 위젯들: 탭 줄, 두 칸 선택, 값 표시 슬라이더, 오버레이 위치 미니맵."""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from typing import Callable, Dict, List, Optional, Tuple

from .theme import BG, EDGE, FONT, GOLD, MUTED, PANEL, PANEL2, TAN, TEXT


class TabBar(tk.Frame):
    """글자 아래에 골드 밑줄이 붙는 탭 줄."""

    def __init__(self, master, tabs: List[Tuple[str, str]], command: Callable[[str], None]):
        super().__init__(master, bg=BG)
        self.command = command
        self.keys = [k for k, _ in tabs]
        self._btns: Dict[str, tk.Button] = {}
        self._lines: Dict[str, tk.Frame] = {}
        self.current = tabs[0][0]
        for i, (key, text) in enumerate(tabs):
            col = tk.Frame(self, bg=BG)
            col.grid(row=0, column=i, sticky="ew")
            self.columnconfigure(i, weight=1, uniform="tab")
            b = tk.Button(col, text=text, command=lambda k=key: self.select(k), relief="flat", bd=0,
                          highlightthickness=0, bg=BG, activebackground=BG, activeforeground=GOLD,
                          cursor="hand2", padx=8, pady=8)
            b.pack(fill="x")
            ln = tk.Frame(col, bg=EDGE, height=3)
            ln.pack(fill="x")
            self._btns[key], self._lines[key] = b, ln
        self._paint()

    def _paint(self) -> None:
        for k in self.keys:
            on = k == self.current
            self._btns[k].configure(fg=GOLD if on else MUTED)
            self._lines[k].configure(bg=GOLD if on else EDGE)

    def select(self, key: str, notify: bool = True) -> None:
        if key not in self._btns:
            return
        self.current = key
        self._paint()
        if notify:
            self.command(key)

    def refresh(self, scale: float) -> None:
        f = tkfont.Font(family=FONT, size=max(9, round(10.5 * scale)), weight="bold")
        for b in self._btns.values():
            b.configure(font=f, pady=round(6 * scale))
        self._font = f


class Segmented(tk.Frame):
    """왼쪽 | 오른쪽 처럼 하나만 고르는 칸."""

    def __init__(self, master, options: List[Tuple[str, str]], variable: tk.StringVar,
                 command: Optional[Callable[[], None]] = None):
        super().__init__(master, bg=TAN, highlightthickness=0, bd=0)
        self.var, self.command = variable, command
        self._btns: Dict[str, tk.Button] = {}
        for i, (text, val) in enumerate(options):
            b = tk.Button(self, text=text, command=lambda v=val: self.choose(v), relief="flat", bd=0,
                          highlightthickness=0, cursor="hand2", padx=10, pady=5)
            b.grid(row=0, column=i, sticky="nsew", padx=(1, 1) if i == 0 else (0, 1), pady=1)
            self.columnconfigure(i, weight=1, uniform="seg")
            self._btns[val] = b
        self.var.trace_add("write", lambda *_: self._paint())
        self._paint()

    def _paint(self) -> None:
        cur = self.var.get()
        for v, b in self._btns.items():
            on = v == cur
            b.configure(bg=GOLD if on else PANEL2, fg="#101010" if on else TEXT,
                        activebackground=GOLD if on else "#2c2a22", activeforeground="#101010" if on else GOLD)

    def choose(self, val: str) -> None:
        self.var.set(val)
        if self.command:
            self.command()

    def refresh(self, scale: float) -> None:
        f = tkfont.Font(family=FONT, size=max(9, round(10 * scale)), weight="bold")
        for b in self._btns.values():
            b.configure(font=f, pady=round(4 * scale))
        self._font = f


class SliderRow(tk.Frame):
    """이름 | 슬라이더 | 지금 값. 값은 슬라이더를 움직이는 동안 바로 바뀐다."""

    def __init__(self, master, label: str, variable: tk.DoubleVar, lo: float, hi: float,
                 fmt: Callable[[float], str], on_change: Optional[Callable[[], None]] = None,
                 on_release: Optional[Callable[[], None]] = None):
        super().__init__(master, bg=BG)
        self.var, self.fmt = variable, fmt
        self.name = ttk.Label(self, text=label, width=9)
        self.name.grid(row=0, column=0, sticky="w", padx=(0, 12))
        self.scale = ttk.Scale(self, from_=lo, to=hi, variable=variable, command=self._moved)
        self.scale.grid(row=0, column=1, sticky="ew")
        self.value = ttk.Label(self, text=fmt(variable.get()), style="Muted.TLabel", anchor="e", width=6)
        self.value.grid(row=0, column=2, sticky="e", padx=(10, 0))
        self.columnconfigure(1, weight=1)
        self._on_change = on_change
        if on_release:
            self.scale.bind("<ButtonRelease-1>", lambda _e: on_release())

    def _moved(self, _v=None) -> None:
        self.value.configure(text=self.fmt(self.var.get()))
        if self._on_change:
            self._on_change()

    def set(self, v: float) -> None:
        self.var.set(v)
        self.value.configure(text=self.fmt(v))


class OverlayMinimap(tk.Canvas):
    """게임 창을 본뜬 작은 그림. 안의 상자(오버레이)를 끌어서 왼쪽/오른쪽과 높이를 정한다."""

    BOX_W = 0.17  # 상자 너비 (미니맵 너비 대비)
    BOX_H = 0.34  # 상자 높이 (미니맵 높이 대비)
    MAX_Y = 0.85

    def __init__(self, master, side: str, y: float, on_move: Optional[Callable[[str, float], None]] = None,
                 on_drop: Optional[Callable[[str, float], None]] = None):
        super().__init__(master, bg=PANEL, highlightthickness=1, highlightbackground=TAN, bd=0, cursor="fleur")
        self.side, self.y = side if side in ("left", "right") else "left", min(max(float(y), 0.0), self.MAX_Y)
        self.on_move, self.on_drop = on_move, on_drop
        self._grab = (0.0, 0.0)
        self._mw = self._mh = 1
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)

    def set(self, side: str, y: float) -> None:
        self.side = side if side in ("left", "right") else "left"
        self.y = min(max(float(y), 0.0), self.MAX_Y)
        self._draw()

    def size_for(self, width: int) -> None:
        self.configure(width=width, height=round(width * 0.42))

    def _box(self) -> Tuple[float, float, float, float]:
        w, h = self._mw, self._mh
        bw, bh = w * self.BOX_W, h * self.BOX_H
        x0 = 6 if self.side == "left" else w - 6 - bw
        y0 = self.y * h
        return x0, y0, x0 + bw, y0 + bh

    def _draw(self) -> None:
        self._mw, self._mh = max(self.winfo_width(), 2), max(self.winfo_height(), 2)
        self.delete("all")
        w, h = self._mw, self._mh
        for i in range(-h, w, 18):  # 사선 무늬
            self.create_line(i, h, i + h, 0, fill="#1b1b21", width=8)
        x0, y0, x1, y1 = self._box()
        self.create_rectangle(x0, y0, x1, y1, outline=GOLD, width=2, fill="#2a2412")
        cell_w, cell_h = (x1 - x0 - 12) / 2, (y1 - y0 - 12) / 3
        for r in range(3):
            for c in range(2):
                a, b = x0 + 4 + c * (cell_w + 4), y0 + 4 + r * (cell_h + 4)
                self.create_rectangle(a, b, a + cell_w, b + cell_h, outline="", fill=GOLD if (r, c) == (0, 0) else "#5b5448")
        self.create_text(w - 8, h - 6, text="LimbusCompany 창", fill=MUTED, anchor="se",
                         font=(FONT, max(8, int(h / 16))))

    def _press(self, e) -> None:
        x0, y0, x1, y1 = self._box()
        inside = x0 <= e.x <= x1 and y0 <= e.y <= y1
        self._grab = (e.x - x0, e.y - y0) if inside else ((x1 - x0) / 2, (y1 - y0) / 2)
        self._drag(e)

    def _drag(self, e) -> None:
        w, h = self._mw, self._mh
        bw = w * self.BOX_W
        cx = e.x - self._grab[0] + bw / 2
        self.side = "left" if cx < w / 2 else "right"
        self.y = min(max((e.y - self._grab[1]) / h, 0.0), self.MAX_Y)
        self._draw()
        if self.on_move:
            self.on_move(self.side, self.y)

    def _release(self, _e) -> None:
        if self.on_drop:
            self.on_drop(self.side, round(self.y, 3))


def fit_wrap(label, pad: int = 6, min_wrap: int = 80):
    """글자 길이에 창이 맞춰지지 않게 한다: 라벨이 자기 글자 폭을 요구하지 않고(width=1), 창이 주는 폭에 맞춰 줄바꿈한다.
    라벨은 grid sticky="ew" 로 가로를 채워야 한다."""
    label.configure(width=1)
    label.bind("<Configure>", lambda e: label.configure(wraplength=max(min_wrap, e.width - pad)), add="+")
    return label
