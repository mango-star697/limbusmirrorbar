"""메인 창에서 쓰는 작은 위젯들: 탭 줄, 두 칸 선택, 값 표시 슬라이더, 오버레이 위치 미니맵."""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from typing import Callable, Dict, List, Optional, Tuple

from . import skinpng as SP
from .theme import BG, BTN, EDGE, FONT, GOLD, GOLD_HI, HOVER, LINE, MUTED, PANEL, PANEL2, SELECT, TAN, TEXT


class TabBar(tk.Frame):
    """글자 아래에 골드 밑줄이 붙는 탭 줄."""

    def __init__(self, master, tabs: List[Tuple[str, str]], command: Callable[[str], None]):
        super().__init__(master, bg=BG)
        self.command = command
        self.keys = [k for k, _ in tabs]
        self._btns: Dict[str, tk.Button] = {}
        self._lines: Dict[str, tk.Label] = {}
        self._line_cache: Dict[Tuple[int, bool], object] = {}
        self.current = tabs[0][0]
        for i, (key, text) in enumerate(tabs):
            col = tk.Frame(self, bg=BG)
            col.grid(row=0, column=i, sticky="ew")
            self.columnconfigure(i, weight=1, uniform="tab")
            b = tk.Button(col, text=text, command=lambda k=key: self.select(k), relief="flat", bd=0,
                          highlightthickness=0, bg=BG, activebackground=BG, activeforeground=GOLD,
                          cursor="hand2", padx=8, pady=8)
            b.pack(fill="x")
            # width=1: 밑줄 그림 너비가 라벨의 '요청 너비'가 되면, 글자 크기를 줄여도 한 번 늘어난 탭 줄(창 너비)이 줄어들지 않는다
            ln = tk.Label(col, bg=BG, bd=0, highlightthickness=0, width=1, height=2)
            ln.pack(fill="x")
            ln.configure(image=self._line_img(1, False))
            ln.bind("<Configure>", lambda e, k=key: self._resize_line(k, e.width))
            self._btns[key], self._lines[key] = b, ln
        self._paint()

    def _line_img(self, w: int, on: bool):
        """활성 탭: tab_indicator(2px) 를 가로로 늘린 그림. 비활성: 같은 높이의 저대비 선."""
        from PIL import Image, ImageTk

        w = max(1, w)
        key = (w, on)
        if key not in self._line_cache:
            if on:
                im = SP.hstretch("tab_indicator", w, 2)
            else:
                im = Image.new("RGBA", (w, 2), (0x38, 0x34, 0x2f, 255))
            self._line_cache[key] = ImageTk.PhotoImage(im)
        return self._line_cache[key]

    def _resize_line(self, k: str, w: int) -> None:
        if w > 1:
            self._lines[k].configure(image=self._line_img(w, k == self.current))

    def _paint(self) -> None:
        for k in self.keys:
            on = k == self.current
            self._btns[k].configure(fg=GOLD if on else MUTED)
            self._resize_line(k, max(self._lines[k].winfo_width(), 2))

    def select(self, key: str, notify: bool = True) -> None:
        if key not in self._btns:
            return
        self.current = key
        self._paint()
        if notify:
            self.command(key)

    def refresh(self, scale: float, px: float = None) -> None:
        f = tkfont.Font(family=FONT, size=max(9, round(10.5 * scale)), weight="bold")
        for b in self._btns.values():
            b.configure(font=f, pady=round(6 * (px or scale)))
        self._font = f


class Segmented(tk.Frame):
    """왼쪽 | 오른쪽 처럼 하나만 고르는 칸."""

    def __init__(self, master, options: List[Tuple[str, str]], variable: tk.StringVar,
                 command: Optional[Callable[[], None]] = None):
        super().__init__(master, bg=EDGE, highlightthickness=0, bd=0)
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
            b.configure(bg=SELECT if on else PANEL, fg=GOLD if on else TEXT,
                        activebackground=SELECT if on else HOVER, activeforeground=GOLD if on else TEXT)

    def choose(self, val: str) -> None:
        self.var.set(val)
        if self.command:
            self.command()

    def refresh(self, scale: float, px: float = None) -> None:
        f = tkfont.Font(family=FONT, size=max(9, round(10 * scale)), weight="bold")
        for b in self._btns.values():
            b.configure(font=f, pady=round(4 * (px or scale)))
        self._font = f


class ImgScale(tk.Canvas):
    """슬라이더: slider_track(비활성 트랙) + slider_fill(진행 트랙) + slider_thumb(손잡이) 에셋을 쓴다.
    트랙은 가로로만 늘리고 손잡이는 따로 얹는다. ttk.Scale 처럼 set / get / command 를 쓸 수 있다."""

    H = 22  # 칸 높이 (손잡이 16 + 여백)

    def __init__(self, master, from_: float, to: float, variable: tk.DoubleVar, command: Optional[Callable] = None):
        super().__init__(master, bg=BG, height=self.H, width=120, highlightthickness=0, bd=0, cursor="hand2")
        self.lo, self.hi, self.var, self.command = from_, to, variable, command
        self._hot = self._down = False
        self._cw = 0
        self._imgs: Dict[Tuple, object] = {}
        self.bind("<Configure>", lambda e: self._draw(e.width))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._up, add="+")
        self.bind("<Enter>", lambda _e: self._set_hot(True))
        self.bind("<Leave>", lambda _e: self._set_hot(False))
        variable.trace_add("write", lambda *_: self._draw(self._cw))

    def _img(self, kind: str, *dims):
        from PIL import ImageTk

        key = (kind,) + dims
        if key not in self._imgs:
            if kind == "track":
                im = SP.hstretch("slider_track", dims[0], 4)
            elif kind == "fill":
                im = SP.hstretch("slider_fill", dims[0], 4)
            else:
                im = SP.fit({"n": "slider_thumb_normal", "h": "slider_thumb_hover", "p": "slider_thumb_pressed"}[kind], 16, 16)
            self._imgs[key] = ImageTk.PhotoImage(im)
        return self._imgs[key]

    def _frac(self) -> float:
        try:
            v = float(self.var.get())
        except (tk.TclError, ValueError):
            v = self.lo
        return min(max((v - self.lo) / ((self.hi - self.lo) or 1), 0.0), 1.0)

    def _draw(self, w: int) -> None:
        self._cw = w = max(int(w), 40)
        self.delete("all")
        pad, y = 8, self.H // 2
        span = w - 2 * pad
        x = pad + round(self._frac() * span)
        self.create_image(pad - 2, y, image=self._img("track", span + 4), anchor="w")
        if x > pad:
            self.create_image(pad - 2, y, image=self._img("fill", x - pad + 2), anchor="w")
        self.create_image(x, y, image=self._img("p" if self._down else ("h" if self._hot else "n")))

    def _value_at(self, px: float) -> float:
        span = max(self._cw - 16, 1)
        f = min(max((px - 8) / span, 0.0), 1.0)
        return self.lo + f * (self.hi - self.lo)

    def _press(self, e) -> None:
        self._down = True
        self.set(self._value_at(e.x))

    def _drag(self, e) -> None:
        self.set(self._value_at(e.x))

    def _up(self, _e) -> None:
        self._down = False
        self._draw(self._cw)

    def _set_hot(self, on: bool) -> None:
        self._hot = on
        self._draw(self._cw)

    def get(self) -> float:
        return float(self.var.get())

    def set(self, v: float) -> None:
        v = min(max(float(v), self.lo), self.hi)
        self.var.set(v)
        self._draw(self._cw)
        if self.command:
            self.command(v)


NAME_W = 12  # 이름 칸 너비(글자 수): 한글 6자("아이콘 크기")가 잘리지 않게


class SliderRow(tk.Frame):
    """이름 | 슬라이더 | 지금 값. 값은 슬라이더를 움직이는 동안 바로 바뀐다."""

    def __init__(self, master, label: str, variable: tk.DoubleVar, lo: float, hi: float,
                 fmt: Callable[[float], str], on_change: Optional[Callable[[], None]] = None,
                 on_release: Optional[Callable[[], None]] = None):
        super().__init__(master, bg=BG)
        self.var, self.fmt = variable, fmt
        self.name = ttk.Label(self, text=label, width=NAME_W)
        self.name.grid(row=0, column=0, sticky="w", padx=(0, 12))
        self.scale = ImgScale(self, lo, hi, variable, command=self._moved)
        self.scale.grid(row=0, column=1, sticky="ew")
        self.value = ttk.Label(self, text=fmt(variable.get()), style="Value.TLabel", anchor="e", width=6)
        self.value.grid(row=0, column=2, sticky="e", padx=(10, 0))
        self.columnconfigure(1, weight=1)
        self._on_change = on_change
        if on_release:
            self.scale.bind("<ButtonRelease-1>", lambda _e: on_release(), add="+")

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
        super().__init__(master, bg=BG, highlightthickness=0, bd=0, cursor="fleur")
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
        from PIL import Image, ImageTk

        self._mw, self._mh = max(self.winfo_width(), 2), max(self.winfo_height(), 2)
        self.delete("all")
        w, h = self._mw, self._mh
        key = (w, h)
        if getattr(self, "_bgkey", None) != key:  # 배경: preview_surface(9-slice) 위에 dot_grid_tile 을 반복
            surf = SP.nine("preview_surface", w, h).copy()
            dots = SP.tiled("dot_grid_tile", w, h, "#00000000")
            surf.alpha_composite(dots)
            self._bgimg = ImageTk.PhotoImage(surf)
            self._bgkey = key
        self.create_image(0, 0, image=self._bgimg, anchor="nw")
        x0, y0, x1, y1 = self._box()
        cw, ch = max(4, round((x1 - x0) / 2)), max(4, round((y1 - y0) / 3))
        if getattr(self, "_tilekey", None) != (cw, ch):
            self._tiles = (ImageTk.PhotoImage(SP.fit("overlay_tile_selected", cw, ch)), ImageTk.PhotoImage(SP.fit("overlay_tile_empty", cw, ch)))
            self._tilekey = (cw, ch)
        for r in range(3):
            for c in range(2):
                self.create_image(round(x0) + c * cw, round(y0) + r * ch, image=self._tiles[0 if (r, c) == (0, 0) else 1], anchor="nw")
        self.create_text(w - 10, h - 8, text="LimbusCompany 창", fill=MUTED, anchor="se",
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


GOLD_ARROW = "#dfbd76"


class PillSelect(tk.Canvas):
    """둥근 알약 모양 드롭다운. 값은 variable(문자열)에 들어가고, 칸에는 fmt(값) 으로 꾸민 글자가 보인다 (예: 'Lv. 50')."""

    def __init__(self, master, variable: tk.StringVar, values, fmt=lambda v: str(v), width: int = 230, height: int = 38,
                 font=None, on_change: Optional[Callable[[], None]] = None, bg=None, fill=None, line=None, fg=None, accent=None,
                 editable: bool = True, placeholder: str = "선택", flat: bool = False):
        from .theme import BG as _BG, EDGE as _EDGE, GOLD as _GOLD, PANEL2 as _P2, TEXT as _T

        self.bg, self.fill, self.line, self.fg, self.accent = bg or _BG, fill or _P2, line or _EDGE, fg or _T, accent or _GOLD
        super().__init__(master, width=width, height=height, bg=self.bg, highlightthickness=0, bd=0, cursor="hand2")
        self.var, self.values, self.fmt, self.font, self.on_change = variable, [str(v) for v in values], fmt, font, on_change
        self.editable, self.placeholder, self.flat = editable, placeholder, flat
        self.w, self.h = width, height
        self._pop: Optional[tk.Toplevel] = None
        self._hover = False
        import tkinter.font as tkfont

        self._font = tkfont.Font(font=font) if font else tkfont.nametofont("TkDefaultFont")
        self._prefix = fmt("") if fmt("") != "" else ""
        self.ev = tk.StringVar(value=variable.get())
        self.entry = tk.Entry(self, textvariable=self.ev, bg=self.fill, fg=self.fg, insertbackground=self.accent, relief="flat", bd=0,
                              highlightthickness=0, font=font, width=4)
        self.entry.bind("<KeyRelease>", lambda _e: self._typed())
        self.entry.bind("<Return>", lambda _e: self._commit())
        self.entry.bind("<FocusOut>", lambda _e: self._commit())
        self.entry.bind("<Up>", lambda _e: self._step(1))
        self.entry.bind("<Down>", lambda _e: self._step(-1))
        self.entry.bind("<FocusIn>", lambda _e: self.entry.select_range(0, "end"))
        self.bind("<Button-1>", self._click)
        self.wheel_owner = True
        self.entry.wheel_owner = True
        for w in (self, self.entry):
            w.bind("<Enter>", lambda _e: self._set_hover(True))
            w.bind("<Leave>", lambda _e: self._set_hover(False))
            w.bind("<MouseWheel>", lambda e: self._step(1 if e.delta > 0 else -1))
            w.bind("<Button-4>", lambda _e: self._step(1))
            w.bind("<Button-5>", lambda _e: self._step(-1))
        self.bind("<Configure>", lambda e: self._resize(e.width, e.height))
        variable.trace_add("write", lambda *_: self._sync())
        self.draw()

    def _sync(self) -> None:
        if self.focus_get() is not self.entry:
            self.ev.set(self.var.get())
        self.draw()

    def _click(self, e) -> None:
        if not self.editable or e.x >= self.w - self.h:  # 오른쪽 화살표 (고르기만 되는 칸은 어디든): 목록 열기
            self.toggle()
        else:
            self.entry.focus_set()

    def _typed(self) -> None:
        """숫자를 치는 대로 범위 안의 값이면 바로 반영한다 (비어 있거나 범위 밖이면 칸을 떠날 때 되돌린다)."""
        t = self.ev.get().strip()
        if t.isdigit() and str(int(t)) in self.values:
            self.var.set(str(int(t)))
            if self.on_change:
                self.on_change()

    def _commit(self) -> None:
        t = self.ev.get().strip()
        if t.isdigit() and self.values:
            n = min(max(int(t), int(self.values[0])), int(self.values[-1]))
            if str(n) in self.values:
                self.var.set(str(n))
                if self.on_change:
                    self.on_change()
        self.ev.set(self.var.get())

    def _step(self, d: int) -> str:
        if not self.editable:
            return "break"
        cur = self.var.get()
        i = self.values.index(cur) if cur in self.values else 0
        j = min(max(i + d, 0), len(self.values) - 1)
        self.var.set(self.values[j])
        self.ev.set(self.values[j])
        if self.on_change:
            self.on_change()
        return "break"

    def _resize(self, w: int, h: int) -> None:
        if (w, h) != (self.w, self.h) and w > 4 and h > 4:
            self.w, self.h = w, h
            self.draw()

    def _set_hover(self, on: bool) -> None:
        self._hover = on
        self.draw()

    def draw(self) -> None:
        self.delete("all")
        w, h, r = self.w, self.h, self.h / 2
        if self.flat:  # 각진 칸 + 오른쪽 금색 ▼ (지피티 시안)
            self.create_rectangle(0, 0, w - 1, h - 1, fill=self.fill, outline=self.accent if self._hover or self._pop else self.line)
            if not self.editable:
                v = self.var.get()
                self.create_text(10, h / 2, text=self.fmt(v) if v != "" else self.placeholder, anchor="w",
                                 fill=self.fg if v != "" else self.line, font=self.font, width=max(10, w - h - 12))
            else:
                pre = self.fmt("") if self.fmt("") else ""
                self.create_text(10, h / 2, text=pre, anchor="w", fill=self.fg, font=self.font)
                px = 10 + self._font.measure(pre) + 2
                self.create_window(px, h / 2, window=self.entry, anchor="w", width=max(20, int(w - h - px)))
            cx, cy = w - h / 2, h / 2
            self.create_polygon(cx - 5, cy - 2, cx + 5, cy - 2, cx, cy + 4, fill=GOLD_ARROW, outline="")
            return
        import math

        flat = []
        for k in range(0, 181, 10):  # 오른쪽 반원 → 왼쪽 반원으로 둥글게
            t = math.radians(k - 90)
            flat += [w - r + (r - 1) * math.cos(t), r + (r - 1) * math.sin(t)]
        for k in range(0, 181, 10):
            t = math.radians(k + 90)
            flat += [r + (r - 1) * math.cos(t), r + (r - 1) * math.sin(t)]
        self.create_polygon(flat, fill=self.fill, outline=self.accent if self._hover or self._pop else self.line, width=1)
        if not self.editable:
            v = self.var.get()
            self.create_text(r, h / 2, text=self.fmt(v) if v != "" else self.placeholder, anchor="w",
                             fill=self.fg if v != "" else self.line, font=self.font, width=max(10, w - h - r // 2))
        else:
            pre = self.fmt("") if self.fmt("") else ""
            self.create_text(r, h / 2, text=pre, anchor="w", fill=self.fg, font=self.font)
            px = r + self._font.measure(pre) + 2
            self.create_window(px, h / 2, window=self.entry, anchor="w", width=max(20, int(w - h - px)))
        cx, cy = w - r, h / 2
        self.create_line(cx - 5, cy - 2, cx, cy + 3, cx + 5, cy - 2, fill=self.line if not self._pop else self.accent, width=2)

    def toggle(self) -> None:
        if self._pop is not None:
            self.close()
            return
        pop = tk.Toplevel(self)
        self._pop = pop
        pop.overrideredirect(True)
        self.update_idletasks()
        n = min(len(self.values), 8)
        lb = tk.Listbox(pop, height=n, activestyle="none", bg=self.fill, fg=self.fg, selectbackground=self.accent, selectforeground=self.bg,
                        relief="flat", highlightthickness=1, highlightbackground=self.accent, font=self.font, exportselection=False)
        sb = tk.Scrollbar(pop, command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        for v in self.values:
            lb.insert("end", self.fmt(v))
        cur = self.var.get()
        if cur in self.values:
            i = self.values.index(cur)
            lb.selection_set(i)
            lb.see(i)
        lb.pack(side="left", fill="both", expand=True)
        if len(self.values) > n:
            sb.pack(side="right", fill="y")
        pop.geometry(f"{self.winfo_width()}x{lb.winfo_reqheight()}+{self.winfo_rootx()}+{self.winfo_rooty() + self.winfo_height() + 2}")
        lb.bind("<ButtonRelease-1>", lambda _e: self._pick(lb))
        lb.bind("<Return>", lambda _e: self._pick(lb))
        pop.bind("<Escape>", lambda _e: self.close())
        pop.bind("<FocusOut>", lambda _e: self.after(80, self._check_focus))
        lb.focus_set()
        self.draw()

    def _check_focus(self) -> None:
        if self._pop is not None and self.focus_displayof() is None:
            self.close()

    def _pick(self, lb: tk.Listbox) -> None:
        sel = lb.curselection()
        if sel:
            self.var.set(self.values[sel[0]])
            if self.on_change:
                self.on_change()
        self.close()

    def close(self) -> None:
        if self._pop is not None:
            try:
                self._pop.destroy()
            except tk.TclError:
                pass
        self._pop = None
        self.draw()
