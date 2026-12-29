"""합성 E.G.O 기프트 효과 보기 (별도 창). 이름·재료·효과로 찾아서 조합식과 효과를 읽는다.

Glass Overlay 에셋 팩(assets/ui_glass, *_compat)을 그대로 쓴다: 창 바탕 · 패널 · 입력창 · 드롭다운 · 결과 선택행 · 스크롤바 ·
투명도 슬라이더 · 항상 위 체크박스. 메인 창의 Sepia 테마와는 따로 쓴다 (공통 테마를 바꾸지 않는다).
창 전체 투명도(tkinter -alpha)를 한 번만 적용하므로 compat PNG 를 쓰고, 실제 배경 블러는 하지 않는다.
"""
from __future__ import annotations

import re
import tkinter as tk
import tkinter.font as tkfont
from typing import Callable, Dict, List, Optional, Tuple

from PIL import Image, ImageTk

from . import dwmglass, imecomp
from . import skinpng as SP
from .synthdata import SYNTH
from . import egoicons, keywordicons, persondata
from .giftcatalog import used_in
from .synthfind import ALL, KINDS, keywords, recipe_tokens, search
from . import effectstages, giftcombos, screenfit
from .theme import FONT, apply_titlebar

ALPHA_MIN = 0.90  # 창 전체 투명도는 글자까지 옅어지므로 90% 아래로는 내리지 않는다
GLASS_MAX = 0.5  # 유리 효과 본문 차콜 농도의 상한 (이보다 짙으면 아크릴 위에서 오히려 밝은 회색으로 번진다)
CHARCOAL = (20, 24, 29)
# 유리 효과일 때 위젯 바탕: RGBA 에셋(panel 17,25,34 @23% / input 15,25,33 @51%)을 검정 위에 올린 색 (거의 검정 = 아크릴이 비침)
GLASS_PANEL = "#040608"
GLASS_FIELD = "#080d11"
READ_PANEL = "#171b20"  # 오른쪽 본문 패널: 유리 위에서도 비치지 않는 짙은 차콜 (불투명)
READ_EDGE = (74, 84, 96)  # 그 패널의 1px 테두리
BODY_GROW = 1.2  # 오른쪽 효과 본문은 예전보다 20% 크게
ROMAN = {1: "Ⅰ", 2: "Ⅱ", 3: "Ⅲ", 4: "Ⅳ", 5: "Ⅴ"}

# manifest.json (Glass Overlay) 색
WINDOW = "#202c38"  # window_compat
PANEL = "#263542"  # panel_compat
FIELD = "#17232f"  # input_compat
INK = "#eef3f8"  # text
SOFT = "#a9bbcd"  # muted
# 키워드 글자색: 게임 안 조각 아이콘 색을 기준으로, 어두운 도감 배경에서 작은 글자도 읽히게 밝기를 올린 값
KW_COLOR = {
    "화상": "#FF9898", "출혈": "#FFB56B", "진동": "#F5D65C", "파열": "#A6DB70",
    "침잠": "#AED7FF", "호흡": "#91B9FF", "충전": "#D4A6EF",
}


# 목록 행 배경 (기본 / 마우스 오버 / 선택). 선택 행은 실제 에셋 색보다 살짝 밝게 잡아 여유를 둔다.
ROW_BG = {"normal": (38, 53, 66), "hover": (50, 72, 90), "selected": (65, 93, 119)}


def _lum(c) -> float:
    f = lambda v: v / 255 / 12.92 if v / 255 <= 0.03928 else ((v / 255 + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])


def contrast(a, b) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _rgb(h: str):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def kw_color(name: str, state: str = "normal") -> str:
    """키워드 이름 → 글자색. 색표에 없는 글(공격 유형 등)은 보조색.
    배경과의 대비가 4.5:1 에 못 미치면 같은 색 계열 안에서 흰색 쪽으로 밝기만 올린다."""
    base = KW_COLOR.get((name or "").strip())
    if base is None:
        return SOFT
    c, bg = _rgb(base), ROW_BG.get(state, ROW_BG["normal"])
    for k in range(0, 101, 2):  # 0~100% 흰색 섞기
        m = tuple(round(v + (255 - v) * k / 100) for v in c)
        if contrast(m, bg) >= 4.6:
            return "#%02X%02X%02X" % m
    return "#FFFFFF"
SKY = "#a6c8e4"  # heading
TITLE = "#f4dbab"  # title
ACCENT = "#9bc2e2"  # accent
def glass_body(w: int, h: int, level: float) -> Image.Image:
    """유리 효과일 때 창 바탕: 어두운 차콜을 level(0~GLASS_MAX) 농도로 깐 한 장."""
    a = round(255 * min(max(level, 0.0), GLASS_MAX))
    return Image.new("RGBA", (max(2, w), max(2, h)), CHARCOAL + (a,))


class Photos:
    """에셋 9-slice 결과를 크기별로 캐시해서 PhotoImage 로 돌려준다 (이미지 객체가 지워지지 않게 붙잡아 둔다)."""

    def __init__(self) -> None:
        self._c: Dict[Tuple, ImageTk.PhotoImage] = {}

    def nine(self, name: str, w: int, h: int) -> ImageTk.PhotoImage:
        key = ("n", name, w, h)
        if key not in self._c:
            self._c[key] = ImageTk.PhotoImage(SP.nine(name, max(2, w), max(2, h)))
        return self._c[key]

    def fit(self, name: str, w: int, h: int) -> ImageTk.PhotoImage:
        key = ("f", name, w, h)
        if key not in self._c:
            self._c[key] = ImageTk.PhotoImage(SP.fit(name, w, h))
        return self._c[key]


class GlassScrollbar(tk.Canvas):
    """가는 둥근 스크롤바 (홈은 안 보이고 손잡이만 은은하게)."""

    def __init__(self, master, command: Callable, width: int = 10, bg: str = PANEL):
        super().__init__(master, width=width, bg=bg, highlightthickness=0, bd=0)
        self.px = Photos()
        self.hot = False
        self.command = command
        self.lo, self.hi = 0.0, 1.0
        self._drag: Optional[float] = None
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", lambda _e: setattr(self, "_drag", None))
        self.bind("<Enter>", lambda _e: self._hover(True))
        self.bind("<Leave>", lambda _e: self._hover(False))

    def _hover(self, on: bool) -> None:
        self.hot = on
        self._draw()

    def set(self, lo, hi) -> None:
        self.lo, self.hi = float(lo), float(hi)
        self._draw()

    def _thumb(self):
        h = max(self.winfo_height(), 2)
        top, bot = self.lo * h, self.hi * h
        if bot - top < 28:
            mid = (top + bot) / 2
            top, bot = mid - 14, mid + 14
        top = max(1.0, min(top, h - 29.0))
        bot = min(float(h - 1), max(bot, top + 28))
        return top, bot

    def _draw(self) -> None:
        self.delete("all")
        if self.hi - self.lo >= 0.999:
            return
        w = max(self.winfo_width(), 6)
        top, bot = self._thumb()
        tw = min(8, w)  # 손잡이 폭은 8 로 고정, 세로로만 늘린다
        self.create_image(w // 2, round(top), anchor="n",
                          image=self.px.nine("glass_scrollbar_thumb_hover" if (self.hot or self._drag is not None) else "glass_scrollbar_thumb", tw, max(8, round(bot - top))))

    def _press(self, e) -> None:
        top, bot = self._thumb()
        if top <= e.y <= bot:
            self._drag = e.y - top
        else:
            self.command("scroll", -1 if e.y < top else 1, "pages")

    def _move(self, e) -> None:
        if self._drag is None:
            return
        self.command("moveto", max(0.0, min(1.0, (e.y - self._drag) / max(self.winfo_height(), 1))))


class GlassList(tk.Canvas):
    """항목 목록. 선택 항목은 glass_list_selected, 마우스를 올린 항목은 glass_list_hover 에셋. tk.Listbox 처럼 쓰는 최소한의 메서드를 갖췄다.

    항목은 왼쪽 글(이름)과, 있으면 오른쪽 보조 글(aux, 보조색)로 이루어진다. 보조 글은 모든 줄이 같은 세로 열에 맞춰 서고,
    이름이 길면 줄바꿈해서 (최대 3줄) 행 높이가 그만큼 늘어난다."""

    MAX_LINES = 3

    def __init__(self, master, font, row_h: int, bg: str = PANEL, yscrollcommand: Optional[Callable] = None):
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, takefocus=1)
        self.font, self.row_h, self.yscrollcommand = font, row_h, yscrollcommand
        self.items: List[str] = []
        self.aux: List[str] = []
        self.sel: Optional[int] = None
        self.heads: set = set()  # 고를 수 없는 묶음 제목 줄
        self.top = 0.0  # 맨 위 픽셀
        self.px = Photos()
        self.hover: Optional[int] = None
        self.sfx = "_compat"  # 유리 효과일 때 "_rgba"
        self._lay = None  # (폭, 글꼴, 행 높이, 항목 수) -> (줄 목록들, 누적 y 위치)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda _e: self._set_hover(None))
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Button-1>", self._click)
        self.bind("<MouseWheel>", lambda e: self._wheel(-1 if e.delta > 0 else 1))
        self.bind("<Button-4>", lambda _e: self._wheel(-1))
        self.bind("<Button-5>", lambda _e: self._wheel(1))
        self.bind("<Up>", lambda _e: self._step(-1))
        self.bind("<Down>", lambda _e: self._step(1))

    # --- tk.Listbox 처럼 ---
    def size(self) -> int:
        return len(self.items)

    def get(self, i: int) -> str:
        return self.items[i]

    def delete(self, a, b=None) -> None:  # delete(0, "end") 만 쓴다
        self.items = []
        self.aux = []
        self.heads = set()
        self._lay = None
        self.sel = None
        self.top = 0.0
        self._draw_later()

    def insert(self, _where, text: str, aux: str = "", head: bool = False) -> None:
        if head:
            self.heads.add(len(self.items))
        self.items.append(text)
        self.aux.append(aux)
        self._lay = None
        self._draw_later()  # 몇백 줄을 연달아 넣어도 한 번만 그린다

    def _draw_later(self) -> None:
        if getattr(self, "_dl", None) is None:
            try:
                self._dl = self.after_idle(self._draw_now)
            except tk.TclError:
                self._dl = None

    def _draw_now(self) -> None:
        self._dl = None
        self._draw()

    def curselection(self):
        return () if self.sel is None else (self.sel,)

    def selection_clear(self, *_a) -> None:
        self.sel = None
        self._draw()

    def selection_set(self, i: int) -> None:
        self.sel = i if 0 <= i < len(self.items) else None
        self._draw_later()

    def see(self, i: int) -> None:
        """i 번 항목이 보이게 스크롤한다."""
        if not 0 <= i < len(self.items):
            return
        _lines, ys, _ax, total = self._layout()
        h = max(self.winfo_height(), 1)
        if ys[i] < self.top:
            self.top = ys[i]
        elif ys[i + 1] > self.top + h:
            self.top = ys[i + 1] - h
        self.top = max(0.0, min(self.top, max(0.0, total - h)))
        self._draw_later()

    # --- 줄바꿈 · 행 높이 ---
    def _fonts(self):
        key = tuple(self.font) if not isinstance(self.font, str) else self.font
        if getattr(self, "_fkey", None) != key:
            self._fkey = key
            self._mfont = tkfont.Font(font=self.font)
            self._afont = tkfont.Font(font=self.font)
            try:
                self._afont.configure(size=max(7, abs(int(self._afont.cget("size"))) - 1) * (1 if int(self._afont.cget("size")) > 0 else -1))
            except (tk.TclError, ValueError):
                pass
        return self._mfont, self._afont

    def _wrap(self, text: str, max_w: int) -> List[str]:
        f = self._fonts()[0]
        if f.measure(text) <= max_w:
            return [text]
        lines: List[str] = []
        cur = ""
        for word in text.split(" "):
            trial = (cur + " " + word) if cur else word
            if f.measure(trial) <= max_w:
                cur = trial
                continue
            if cur:
                lines.append(cur)
                cur = ""
            while f.measure(word) > max_w and len(word) > 1:  # 한 낱말이 한 줄보다 길면 글자 단위로 자른다
                k = len(word)
                while k > 1 and f.measure(word[:k]) > max_w:
                    k -= 1
                lines.append(word[:k])
                word = word[k:]
            cur = word
        if cur:
            lines.append(cur)
        if len(lines) > self.MAX_LINES:
            lines = lines[: self.MAX_LINES]
            lines[-1] = self._fit(lines[-1] + " …", max_w)
        return lines

    def _layout(self):
        """(줄 목록, 행 시작 y 목록, 보조 열 x, 전체 높이). 폭 · 글꼴 · 항목이 그대로면 다시 계산하지 않는다."""
        w = max(self.winfo_width(), 10)
        mf, af = self._fonts()
        key = (w, self._fkey, self.row_h, len(self.items))
        if self._lay is not None and self._lay[0] == key:
            return self._lay[1]
        aux_w = max((af.measure(a) for a in self.aux if a), default=0)
        gap = 10 if aux_w else 0
        text_w = max(40, w - 18 - 8 - aux_w - gap)
        ls = mf.metrics("linespace")
        pad = max(8, self.row_h - ls)
        lines_all, ys, y = [], [], 0
        for t in self.items:
            ln = self._wrap(t, text_w)
            lines_all.append(ln)
            ys.append(y)
            y += max(self.row_h, len(ln) * ls + pad)
        ys.append(y)
        res = (lines_all, ys, w - 8 - aux_w, y)
        self._lay = (key, res)
        return res

    def _index_at(self, y: float) -> int:
        from bisect import bisect_right
        ys = self._layout()[1]
        return bisect_right(ys, y) - 1

    # --- 스크롤 ---
    def _total(self) -> float:
        return float(self._layout()[3]) if self.items else 0.0

    def _max_top(self) -> float:
        return max(0.0, self._total() - max(self.winfo_height(), 1))

    def yview(self, *args) -> None:
        h = max(self.winfo_height(), 1)
        total = max(self._total(), 1)
        if args and args[0] == "moveto":
            self.top = float(args[1]) * total
        elif args and args[0] == "scroll":
            n = int(args[1])
            self.top += n * (h * 0.9 if args[2] == "pages" else self.row_h)
        self.top = min(max(self.top, 0.0), self._max_top())
        self._draw()

    def _wheel(self, d: int) -> None:
        self.yview("scroll", d * 3, "units")

    def _set_hover(self, i: Optional[int]) -> None:
        if i != self.hover:
            self.hover = i
            self._draw()

    def _motion(self, e) -> None:
        i = self._index_at(e.y + self.top) if self.items else -1
        self._set_hover(i if 0 <= i < len(self.items) and i not in self.heads else None)

    def _click(self, e) -> None:
        self.focus_set()
        i = self._index_at(e.y + self.top) if self.items else -1
        if 0 <= i < len(self.items) and i not in self.heads:
            self.sel = i
            self._draw()
            self.event_generate("<<ListboxSelect>>")

    def _step(self, d: int) -> None:
        if not self.items:
            return
        i = min(max((self.sel if self.sel is not None else -1) + d, 0), len(self.items) - 1)
        while i in self.heads and 0 <= i + d < len(self.items):  # 제목 줄은 건너뛴다
            i += d
        if i in self.heads:
            return
        self.sel = i
        ys = self._layout()[1]
        y, bottom = ys[i], ys[i + 1]
        if y < self.top:
            self.top = float(y)
        elif bottom > self.top + self.winfo_height():
            self.top = float(bottom - self.winfo_height())
        self._draw()
        self.event_generate("<<ListboxSelect>>")

    def _fit(self, text: str, max_w: int) -> str:
        """넘치면 끝을 … 로 줄인다 (목록의 원래 글은 그대로)."""
        f = self._fonts()[0]
        if f.measure(text) <= max_w:
            return text
        while text and f.measure(text + "…") > max_w:
            text = text[:-1]
        return text.rstrip() + "…"

    def _draw(self) -> None:
        self.delete_all()
        w, h = max(self.winfo_width(), 10), max(self.winfo_height(), 10)
        if not self.items:
            if self.yscrollcommand:
                self.yscrollcommand(0.0, 1.0)
            return
        lines_all, ys, aux_x, total = self._layout()
        self.top = min(max(self.top, 0.0), self._max_top())
        first = max(0, self._index_at(self.top))
        mf, af = self._fonts()
        for i in range(first, len(self.items)):
            y = ys[i] - self.top
            if y > h:
                break
            rh = ys[i + 1] - ys[i]
            if i == self.sel or i == self.hover:
                kind = ("glass_list_selected" if i == self.sel else "glass_list_hover") + self.sfx
                self.create_image(1, round(y) + 1, anchor="nw", image=self.px.nine(kind, w - 2, rh - 2))
            if i in self.heads:
                self.create_text(10, y + rh / 2, text=self.items[i], fill=SOFT, font=af, anchor="w")
                continue
            self.create_text(18, y + rh / 2, text="\n".join(lines_all[i]), fill=INK, font=self.font, anchor="w")
            if self.aux[i]:
                self.create_text(aux_x, y + rh / 2, text=self.aux[i], fill=kw_color(self.aux[i], "selected" if i == self.sel else "hover" if i == self.hover else "normal"), font=af, anchor="w")
        if self.yscrollcommand:
            tot = max(total, 1)
            self.yscrollcommand(self.top / tot, min(1.0, (self.top + h) / tot))

    def delete_all(self) -> None:
        tk.Canvas.delete(self, "all")


class SynthWindow:
    def __init__(self, parent: tk.Misc, scale: float = 1.0, on_close: Optional[Callable[[], None]] = None,
                 alpha: float = 0.93, topmost: bool = True, on_prefs: Optional[Callable[[float, bool], None]] = None,
                 glass: bool = False, glass_level: float = 0.25, on_glass: Optional[Callable[[bool, float], None]] = None,
                 icon_of: Optional[Callable[[str], Optional[Image.Image]]] = None,
                 rows: Optional[List[dict]] = None,
                 pack_of: Optional[Callable[[str], List[Tuple[str, Optional[Image.Image]]]]] = None):
        self.on_close, self.on_prefs, self.on_glass = on_close, on_prefs, on_glass
        self.icon_of = icon_of or egoicons.load  # 기프트 이름 -> 그림 (없으면 None)
        self.pack_of = pack_of  # 기프트 이름 -> 이 기프트가 나오는 팩들 [(팩 이름, 표지 그림)]  (팩에서만 나오는 기프트만, 아니면 [])
        self._icons: Dict[Tuple[str, int], Optional[ImageTk.PhotoImage]] = {}
        self.rows = rows if rows is not None else SYNTH  # 합성 기프트만, 또는 일반 · 특수팩 · EX 까지 들어 있는 전체 목록
        self.shown: List[dict] = []
        s = max(0.8, float(scale))
        self.s0 = s  # 설정의 글자 배율. 창을 키우면 이 값에 창 크기 배율(_zoom)을 곱해 쓴다
        self._zoom = 1.0
        self._zoom_job = None
        self.s = s
        self.fs = max(9, round(10 * s))
        win = tk.Toplevel(parent)
        self.win = win
        win.title("도감")
        apply_titlebar(win)
        win.configure(bg=WINDOW)
        gw, gh = screenfit.clamp_size(win, round(880 * s), round(620 * s))
        win.geometry(f"{gw}x{gh}")
        self._base = (max(1, gw), max(1, gh))  # 처음 창 크기: 이보다 커진 비율만큼 글자와 그림을 키운다
        win.minsize(min(round(620 * s), gw), min(round(380 * s), gh))
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(0, weight=1)
        self.px = Photos()
        cv = tk.Canvas(win, bg=WINDOW, highlightthickness=0, bd=0)
        cv.grid(row=0, column=0, sticky="nsew")
        self.cv = cv
        font = (FONT, self.fs)
        self._f_small = tkfont.Font(family=FONT, size=self.fs - 1)
        self._f_body = tkfont.Font(family=FONT, size=self.fs)
        self._popup: Optional[tk.Toplevel] = None

        self.mode = "gift"  # 도감 탭: "gift"(기프트) / "persona"(인격)
        self._ret: Optional[dict] = None  # 기프트에서 인격으로 넘어왔을 때 돌아갈 자리 {name, top}
        self._pcond = ""  # 인격 탭에서 고른 조건 (예: 탄환 획득·소모)
        self.q = tk.StringVar()
        self.kw = tk.StringVar(value=ALL)
        self.count = tk.StringVar()
        self.alpha = tk.DoubleVar(value=min(max(float(alpha), ALPHA_MIN), 1.0))
        self.top = tk.BooleanVar(value=bool(topmost))
        self.glass_ok = dwmglass.supported()  # Windows 11 22H2 이상에서만 '유리 효과' 옵션이 보인다
        self.glass_level = tk.DoubleVar(value=min(max(float(glass_level), 0.0), GLASS_MAX))
        self.glass = tk.BooleanVar(value=False)

        self.entry = tk.Entry(cv, textvariable=self.q, bg=FIELD, fg=INK, insertbackground=ACCENT, relief="flat", bd=0,
                              highlightthickness=0, font=font)
        self.w_entry = cv.create_window(0, 0, window=self.entry, anchor="w")
        self.entry.bind("<FocusIn>", lambda _e: self._focus_ring(True))
        self.entry.bind("<FocusOut>", lambda _e: self._focus_ring(False))
        self._ring = False
        self._sliding = False
        self._manual = False  # 사용자가 직접 검색칸에 쳤으면 자동 검색을 멈춘다 (칸을 비우면 다시 켜진다)
        self._auto_set = False
        self._q_job = None
        self._comp = ""  # 한글 IME 가 조합 중인 (아직 칸에 안 들어간) 글자
        self._ime_job = None

        self.lb = GlassList(cv, (FONT, self.fs + 1), row_h=round(38 * s))  # 목록 이름은 행 높이 안에서 한 단계 키운다
        self.w_lb = cv.create_window(0, 0, window=self.lb, anchor="nw")
        self.sb1 = GlassScrollbar(cv, self.lb.yview, width=round(10 * s))
        self.lb.yscrollcommand = self.sb1.set
        self.w_sb1 = cv.create_window(0, 0, window=self.sb1, anchor="nw")
        self.lb.bind("<<ListboxSelect>>", lambda _e: self.show())

        self.fb = max(self.fs + 1, round(self.fs * BODY_GROW))  # 본문 글자 크기
        self._f_eff = tkfont.Font(family=FONT, size=self.fb)
        self.txt = tk.Text(cv, wrap="word", bg=READ_PANEL, fg=INK, bd=0, highlightthickness=0, padx=round(10 * s), pady=round(6 * s),
                           font=self._f_eff, spacing1=2, spacing3=2, cursor="arrow", insertwidth=0)
        self.w_txt = cv.create_window(0, 0, window=self.txt, anchor="nw")
        self.sb2 = GlassScrollbar(cv, self.txt.yview, width=round(10 * s), bg=READ_PANEL)
        self.txt.configure(yscrollcommand=self.sb2.set)
        self.w_sb2 = cv.create_window(0, 0, window=self.sb2, anchor="nw")
        self.txt.tag_configure("title", font=(FONT, self.fs + 7, "bold"), foreground=TITLE, spacing3=2)
        self.txt.tag_configure("meta", font=(FONT, self.fs), foreground=SOFT, spacing3=4)
        self.txt.tag_configure("head", font=(FONT, self.fb + 1, "bold"), foreground=SKY, spacing1=12)
        # 효과 문단: 한 문단이 줄바꿈될 때는 촘촘하게(spacing2=0), 문단(발동 조건이 바뀌는 효과) 사이에는 반 줄
        self.txt.tag_configure("eff", spacing1=0, spacing2=0, spacing3=max(3, self._f_eff.metrics("linespace") // 2))
        self.txt.tag_configure("note", foreground=SOFT)
        for _k, _c in KW_COLOR.items():  # 제목 아래 키워드 줄만 (효과 본문의 같은 단어는 본문색 그대로)
            self.txt.tag_configure("kw_" + _k, foreground=_c)
        self.txt.tag_configure("link", foreground=SKY, underline=True, spacing3=6)
        self.txt.tag_configure("fcond", font=(FONT, self.fs, "bold"), foreground=INK, spacing3=3)
        self._STAB_ON = dict(foreground=READ_PANEL, background=SKY, font=(FONT, self.fs, "bold"))  # 고른 단계 탭
        self._STAB_OFF = dict(foreground=SOFT, background="#242c35", font=(FONT, self.fs))
        self.txt.tag_configure("stab", spacing1=4, spacing3=6)
        self._blk, self._stage_data, self._stage_idx, self._stage_gift = 0, {}, {}, None
        self._combo_open, self._combo_cur = set(), []
        self.txt.tag_bind("persona_link", "<Button-1>", lambda _e: self._link_persona())
        self.txt.tag_bind("back", "<Button-1>", lambda _e: self.back_to_gift())
        for _tg in ("persona_link", "back"):
            self.txt.tag_bind(_tg, "<Enter>", lambda _e: self.txt.configure(cursor="hand2"))
            self.txt.tag_bind(_tg, "<Leave>", lambda _e: self.txt.configure(cursor="arrow"))
        self.txt.tag_configure("packtag", foreground=SOFT, font=(FONT, self.fs - 1))
        self.txt.tag_configure("pname", foreground=INK, font=(FONT, self.fb, "bold"))
        self.txt.tag_configure("packname", foreground=INK, font=(FONT, self.fs, "bold"))
        self.txt.tag_configure("packhead", foreground=SOFT, font=(FONT, self.fs - 1), spacing1=6)
        self.txt.tag_configure("gap", font=(FONT, max(3, self.fs // 2)), spacing1=0, spacing3=0)
        self.txt.tag_configure("kwname", font=(FONT, self.fb, "bold"), foreground=TITLE)
        self.txt.configure(state="disabled")

        self.q.trace_add("write", self._q_changed)
        self._ime_poll()
        cv.bind("<Configure>", self._on_configure)
        cv.bind("<ButtonPress-1>", self._canvas_click)
        win.bind("<Alt-Left>", lambda _e: self.back_to_gift())
        win.bind("<Escape>", lambda _e: self.back_to_gift() if (self.mode == "persona" and self._ret) else None)
        win.update_idletasks()
        if glass and self.glass_ok and dwmglass.enable(win):
            self.glass.set(True)
            self._recolor()
        self._layout()
        self._apply(save=False)
        self.refresh()
        self.entry.focus_set()

    def _q_changed(self, *_a) -> None:
        if self._auto_set:  # 게임에서 먹은 기프트로 자동 검색: 바로 갱신
            self.refresh()
            return
        self._comp = ""  # 글자가 확정돼 칸에 들어갔으면 조합 글자는 비운다 (칸의 글자에 이미 포함)
        self._manual = bool(self.q.get().strip())  # 사람이 친 글자
        # 한글은 글자를 조합하는 동안에도 값이 계속 바뀐다. 그때마다 목록·본문을 다시 만들면 입력이 끊겨 보이므로 잠깐 모아서 갱신한다
        if self._q_job is not None:
            try:
                self.win.after_cancel(self._q_job)
            except tk.TclError:
                pass
        try:
            self._q_job = self.win.after(40, self._q_refresh)
        except tk.TclError:
            self._q_job = None

    def _query(self) -> str:
        """검색어: 칸의 글자 + 조합 중인 한글 한 글자 (확정 전에도 바로 검색되게)."""
        return imecomp.merge(self.q.get(), self.entry.index("insert"), self._comp)

    def _ime_poll(self) -> None:
        """한글 조합 중인 글자를 40ms 마다 읽어 검색에 반영한다 (Windows 에서만)."""
        self._ime_job = None
        if not self.alive():
            return
        try:
            if imecomp.AVAILABLE:
                comp = imecomp.composing() if self.win.focus_get() is self.entry else ""
                if comp != self._comp:
                    self._comp = comp
                    if comp:
                        self._manual = True
                    self.refresh()
            self._ime_job = self.win.after(40, self._ime_poll)
        except tk.TclError:
            self._ime_job = None

    def _q_refresh(self) -> None:
        self._q_job = None
        if self.alive():
            self.refresh()

    def follow(self, name: str) -> bool:
        """게임에서 먹은 기프트 이름으로 자동 검색한다. 사용자가 직접 검색 중이면 건드리지 않는다."""
        if self._manual or not name or not self.alive():
            return False
        self._auto_set = True
        try:
            self.q.set(name)
        finally:
            self._auto_set = False
        return True

    # ---------- 창 크기에 맞춘 글자 배율 ----------
    def _on_configure(self, _e=None) -> None:
        self._layout()
        if self._zoom_job is not None:
            try:
                self.win.after_cancel(self._zoom_job)
            except tk.TclError:
                pass
        try:
            self._zoom_job = self.win.after(120, self._fit_zoom)  # 끌어서 키우는 동안에는 모았다가 한 번만 바꾼다
        except tk.TclError:
            self._zoom_job = None

    @staticmethod
    def zoom_for(w: int, h: int, base: Tuple[int, int]) -> float:
        """창이 처음 크기보다 커진 비율 (가로 · 세로 중 작은 쪽, 1.0~2.4배, 0.05 단위). 작아져도 1.0 아래로는 안 내려간다."""
        z = min(w / max(1, base[0]), h / max(1, base[1]))
        return min(2.4, max(1.0, round(z * 20) / 20))

    def _fit_zoom(self) -> None:
        self._zoom_job = None
        if not self.alive():
            return
        z = self.zoom_for(self.cv.winfo_width(), self.cv.winfo_height(), self._base)
        if abs(z - self._zoom) >= 0.049:
            self._apply_zoom(z)

    def _apply_zoom(self, z: float) -> None:
        self._zoom = z
        s = self.s0 * z
        self.s = s
        self.fs = max(9, round(10 * s))
        self.fb = max(self.fs + 1, round(self.fs * BODY_GROW))
        self._f_small.configure(size=self.fs - 1)
        self._f_body.configure(size=self.fs)
        self._f_eff.configure(size=self.fb)
        self.entry.configure(font=(FONT, self.fs))
        lb = self.lb
        lb.font, lb.row_h = (FONT, self.fs + 1), round(38 * s)
        if hasattr(lb, "_mfont"):
            del lb._mfont
        t = self.txt
        t.configure(padx=round(10 * s), pady=round(6 * s))
        t.tag_configure("title", font=(FONT, self.fs + 7, "bold"))
        t.tag_configure("meta", font=(FONT, self.fs))
        t.tag_configure("packtag", font=(FONT, self.fs - 1))
        t.tag_configure("packname", font=(FONT, self.fs, "bold"))
        t.tag_configure("pname", font=(FONT, self.fb, "bold"))
        t.tag_configure("packhead", font=(FONT, self.fs - 1))
        t.tag_configure("head", font=(FONT, self.fb + 1, "bold"))
        t.tag_configure("gap", font=(FONT, max(3, self.fs // 2)))
        t.tag_configure("kwname", font=(FONT, self.fb, "bold"))
        t.tag_configure("eff", spacing3=max(3, self._f_eff.metrics("linespace") // 2))
        self._icons.clear()
        self._layout()
        lb.yview("scroll", 0, "units")  # 행 높이가 바뀌었으니 스크롤 위치를 범위 안으로
        lb._draw()
        self.show()

    # ---------- 그리기 · 배치 ----------
    def _layout(self) -> None:
        cv, s = self.cv, self.s
        W, H = max(cv.winfo_width(), 300), max(cv.winfo_height(), 240)
        cv.delete("chrome")
        cv.delete("ctl")
        px = self.px
        # 창 바탕: glass_window_compat (9-slice)
        if self.glass.get():
            self._body_img = ImageTk.PhotoImage(glass_body(W, H, self.glass_level.get()))
            cv.create_image(0, 0, anchor="nw", image=self._body_img, tags="chrome")
        else:
            cv.create_image(0, 0, anchor="nw", image=px.nine("glass_window_compat", W, H), tags="chrome")
        m = round(10 * s)
        pad = round(14 * s)
        ix1, ix2 = m + pad, W - m - pad
        tab_h = round(34 * s)
        by = m + pad + tab_h
        bh = round(38 * s)
        gap = round(12 * s)
        box = max(18, round(18 * s))
        slw = round(120 * s)
        tw = self._f_small.measure("항상 위")
        gw = self._f_small.measure("유리 효과") if self.glass_ok else 0
        lab = self._f_small.measure("투명도")
        cnt_w = self._f_small.measure("000개")
        dw = round(118 * s)
        ic = max(16, round(18 * s))
        find_w = self._f_small.measure("찾기")
        # 오른쪽 묶음(항상 위 · 유리 효과 · 투명도 슬라이더 · 개수) 폭 + 왼쪽(찾기 칸 최소폭 + 분류 드롭다운)이 한 줄에 안 들어가면 두 줄로
        right_w = tw + 8 + box + (gap + gw + 8 + box if self.glass_ok else 0) + gap + 4 + slw + 14 + lab + gap + cnt_w
        left_w = (find_w + 12 + round(150 * s) + gap + dw + gap) if self.mode == "gift" else 0
        two_rows = (ix2 - ix1) < left_w + right_w
        cy = by + bh / 2
        cy2 = cy + (bh + round(8 * s) if two_rows else 0)  # 오른쪽 묶음이 놓이는 줄
        x = ix2 - tw
        cv.create_text(x, cy2, text="항상 위", fill=INK, font=self._f_small, anchor="w", tags=("ctl", "cb"))
        bx = x - 8 - box
        cv.create_image(bx, round(cy2 - box / 2), anchor="nw", tags=("ctl", "cb"),
                        image=px.fit("glass_checkbox_checked" if self.top.get() else "glass_checkbox_unchecked", box, box))
        cv.tag_bind("cb", "<Button-1>", lambda _e: self._toggle_top())
        left = bx
        if self.glass_ok:  # 유리 효과 (Windows 11 아크릴) — 지원 PC 에서만
            gx = bx - gap - gw
            cv.create_text(gx, cy2, text="유리 효과", fill=INK, font=self._f_small, anchor="w", tags=("ctl", "gl"))
            gbx = gx - 8 - box
            cv.create_image(gbx, round(cy2 - box / 2), anchor="nw", tags=("ctl", "gl"),
                            image=px.fit("glass_checkbox_checked" if self.glass.get() else "glass_checkbox_unchecked", box, box))
            cv.tag_bind("gl", "<Button-1>", lambda _e: self._toggle_glass())
            left = gbx
        sx2 = left - gap - 4
        sx1 = sx2 - slw
        self._slider = (sx1, sx2, cy2)
        self._draw_slider()
        cv.create_text(sx1 - 14, cy2, text="투명도", fill=SOFT, font=self._f_small, anchor="e", tags="ctl")
        cx = sx1 - 14 - lab - gap
        cv.create_text(cx, cy2, text=self.count.get(), fill=SOFT, font=self._f_small, anchor="e", tags=("ctl", "count"))
        self._draw_tabs(ix1, m + pad // 2, tab_h)
        # 왼쪽: 찾기 칸 + 분류 드롭다운 (한 줄이면 묶음 왼쪽, 두 줄이면 첫 줄 전체). 인격 탭에서는 쓰지 않는다
        dx2 = (ix2 if two_rows else cx - cnt_w - gap)
        dx1 = dx2 - dw
        self._drop = (dx1, by, dx2, by + bh)
        if self.mode != "gift":
            cv.itemconfigure(self.w_entry, state="hidden")
            fx1 = ix1
        else:
            cv.itemconfigure(self.w_entry, state="normal")
            self._draw_search(ix1, ix2, dx1, dx2, by, bh, cy, find_w, gap, ic, dw, s)
        top = by + bh + round(14 * s) + (bh + round(8 * s) if two_rows else 0)
        self._place_panels(ix1, ix2, top, H, m, pad)

    def _draw_search(self, ix1, ix2, dx1, dx2, by, bh, cy, find_w, gap, ic, dw, s) -> None:
        cv, px = self.cv, self.px
        cv.create_image(round(dx1), by, anchor="nw", image=px.nine(self._inp(False), round(dw), bh), tags=("ctl", "drop"))
        cv.create_text(dx1 + 12, cy, text="필터: " + self.kw.get(), fill=INK, font=self._f_body, anchor="w", tags=("ctl", "drop"))
        cv.create_image(round(dx2 - 8), round(cy), anchor="e", image=px.fit("glass_icon_chevron_down", ic, ic), tags=("ctl", "drop"))
        cv.tag_bind("drop", "<Button-1>", lambda _e: self._open_drop())
        fx1 = ix1 + find_w + 12
        cv.create_text(ix1, cy, text="찾기", fill=SOFT, font=self._f_small, anchor="w", tags="ctl")
        fx2 = dx1 - gap
        self._fw = (max(60, round(fx2 - fx1)), bh)
        self._field = cv.create_image(round(fx1), by, anchor="nw", tags=("ctl", "field"),
                                      image=px.nine(self._inp(self._ring), *self._fw))
        cv.create_image(round(fx1 + 8), round(cy), anchor="w", image=px.fit("glass_icon_search", ic, ic), tags=("ctl", "field"))
        cv.coords(self.w_entry, fx1 + 12 + ic, cy)
        cv.itemconfigure(self.w_entry, width=max(40, self._fw[0] - 24 - ic), height=round(26 * s))

    def _place_panels(self, ix1, ix2, top, H, m, pad) -> None:
        cv, s, px = self.cv, self.s, self.px
        W = max(cv.winfo_width(), 300)
        bot = H - m - pad
        lw = max(round(200 * s), int((ix2 - ix1) * 0.27))
        lx1, lx2 = ix1, ix1 + lw
        rx1, rx2 = lx2 + round(12 * s), ix2
        cv.create_image(round(lx1), round(top), anchor="nw", image=px.nine("glass_panel_rgba" if self.glass.get() else "glass_panel_compat", round(lx2 - lx1), round(bot - top)), tags="chrome")
        self._read_img = self._read_panel(round(rx2 - rx1), round(bot - top))  # 오른쪽 본문: 항상 짙은 차콜 (불투명)
        cv.create_image(round(rx1), round(top), anchor="nw", image=self._read_img, tags="chrome")
        if self.glass.get():
            # 유리는 가장자리 띠와 왼쪽 목록·검색줄에만 비치게 하고, 본문 패널 안쪽은 불투명하게 남긴다
            inset = round(8 * s)
            dwmglass.set_margins(self.win, rx1 + inset, (W - rx2) + inset, top + inset, (H - bot) + inset)
        ip = round(10 * s)
        sbw = round(10 * s)
        cv.coords(self.w_lb, lx1 + ip, top + ip)
        cv.itemconfigure(self.w_lb, width=lw - 2 * ip - sbw, height=bot - top - 2 * ip)
        cv.coords(self.w_sb1, lx2 - ip - sbw + 2, top + ip + 4)
        cv.itemconfigure(self.w_sb1, width=sbw, height=bot - top - 2 * ip - 8)
        cv.coords(self.w_txt, rx1 + ip, top + ip)
        cv.itemconfigure(self.w_txt, width=rx2 - rx1 - 2 * ip - sbw, height=bot - top - 2 * ip)
        cv.coords(self.w_sb2, rx2 - ip - sbw + 2, top + ip + 4)
        cv.itemconfigure(self.w_sb2, width=sbw, height=bot - top - 2 * ip - 8)
        cv.tag_lower("chrome")
        cv.tag_raise("ctl")

    TABS = (("gift", "기프트"), ("persona", "인격"))

    def _draw_tabs(self, x0: int, y0: int, h: int) -> None:
        """창 맨 위 탭: 기프트 | 인격. 고른 탭은 밝은 글자와 아래 줄, 나머지는 보조색."""
        cv, s = self.cv, self.s
        f = tkfont.Font(family=FONT, size=self.fs + 1, weight="bold")
        x = x0
        self._tab_boxes = {}
        for key, label in self.TABS:
            w = f.measure(label) + round(28 * s)
            on = key == self.mode
            tag = ("ctl", "tab_" + key)
            cv.create_text(x + w / 2, y0 + h / 2 - 2, text=label, fill=TITLE if on else SOFT, font=f, tags=tag)
            if on:
                cv.create_line(x + round(8 * s), y0 + h - 3, x + w - round(8 * s), y0 + h - 3, fill=SKY, width=2, tags=tag)
            cv.create_rectangle(x, y0, x + w, y0 + h, outline="", fill="", tags=tag)  # 누르는 자리
            cv.tag_bind("tab_" + key, "<Button-1>", lambda _e, k=key: self.set_mode(k))
            cv.itemconfigure("tab_" + key, state="normal")
            self._tab_boxes[key] = (x, y0, x + w, y0 + h)
            x += w
        cv.configure(cursor="")

    def set_mode(self, mode: str, cond: str = "") -> None:
        """도감 탭을 바꾼다. 인격 탭에서는 왼쪽에 조건 목록, 오른쪽에 그 조건의 인격들이 나온다."""
        if mode not in ("gift", "persona"):
            return
        if mode == "persona" and cond:
            self._pcond = cond
        if mode == self.mode and not cond:
            return
        self.mode = mode
        self._layout()
        if mode == "gift":
            self.refresh()
            ret, self._ret = self._ret, None
            if ret:  # 인격 탭에서 되돌아오면 읽던 기프트를 다시 고른다
                for i, r in enumerate(self.shown):
                    if r["name"] == ret["name"]:
                        self.lb.selection_set(i)
                        self.lb.see(i)
                        self.show()
                        self.txt.yview_moveto(ret.get("top", 0.0))
                        break
            self.entry.focus_set()
        else:
            self._persona_list()

    @staticmethod
    def _gift_persona_cond(r: dict) -> Optional[str]:
        """기프트가 세는 인격 조건: 이름으로 정해진 것(데스페라도) 먼저, 아니면 효과 글에서 인격을 세는 문장(출혈 부여 공격 스킬을 보유한 인격 5인 이상).
        기프트의 분류 키워드(호흡 등)는 보지 않는다. 인격 도감에서 목록을 보여 줄 수 있을 때만 돌려준다."""
        cond = persondata.condition_of_gift(r["name"]) or persondata.condition_from_effect(r.get("effect") or "")
        return cond if cond and persondata.members(cond) else None

    def _link_persona(self) -> None:
        sel = self.lb.curselection()
        if sel and sel[0] < len(self.shown):
            self.open_persona_for(self.shown[sel[0]]["name"])

    def open_persona_for(self, gift: str) -> None:
        """기프트 상세의 '조건에 맞는 인격 보기'."""
        row = next((r for r in self.shown if r["name"] == gift), None) or next((r for r in self.rows if r["name"] == gift), None)
        cond = self._gift_persona_cond(row) if row else None
        if not cond:
            return
        try:
            top = self.txt.yview()[0]
        except tk.TclError:
            top = 0.0
        self._ret = {"name": gift, "top": top}
        self.set_mode("persona", cond)

    def back_to_gift(self) -> None:
        if self._ret:
            self.set_mode("gift")

    def _persona_list(self) -> None:
        conds = list(persondata.CONDITIONS) + list(persondata.KEYWORD_CONDITIONS)
        self._pconds = conds
        self.lb.delete(0, "end")
        for c in conds:
            self.lb.insert("end", c, f"인격 {len(persondata.members(c))}개")
        self.count.set(f"{len(conds)}개")
        self.cv.itemconfigure("count", text=self.count.get())
        if conds:
            self.lb.selection_set(conds.index(self._pcond) if self._pcond in conds else 0)
        self.show()

    def _put_conditional(self, pid, c, inline: bool = False) -> None:
        """'조건부 진동 ※ 엄숙한 애도 E.G.O 2해석 이상 장착 시'."""
        t = self.txt
        tags = ("kw_" + c.keyword,) if c.keyword in KW_COLOR else ()
        t.insert("end", "   " if inline else "", "note")
        t.insert("end", "조건부 ", "note")
        t.insert("end", c.keyword, tags)
        t.insert("end", f" ※ {c.when}", "note")  # 도감은 알려 주는 화면이라 '조건 확인 필요'는 쓰지 않는다
        if not inline:
            t.insert("end", "\n")

    def _show_persona(self) -> None:
        t = self.txt
        t.configure(state="normal")
        t.delete("1.0", "end")
        sel = self.lb.curselection()
        conds = getattr(self, "_pconds", [])
        if not sel or sel[0] >= len(conds):
            t.insert("end", "고를 조건이 없어요", "meta")
            t.configure(state="disabled")
            return
        cond = conds[sel[0]]
        self._pcond = cond
        if self._ret:  # 기프트에서 넘어왔으면 맨 위에 돌아가는 길
            t.insert("end", f"← {self._ret['name']} 기프트로 돌아가기\n", ("link", "back"))
        t.insert("end", cond + "\n", "title")
        groups = persondata.by_sinner(cond)
        n = sum(len(g[2]) for g in groups)
        t.insert("end", f"수감자 {len(groups)}명, 인격 {n}개\n", "meta")
        if cond == "탄환 획득·소모":
            t.insert("end", "장착한 E.G.O 와 관계없이 이 인격이면 탄환을 쓰는 인격으로 셉니다. 한 인격은 한 명으로만 셉니다.\n", "note")
        if cond in persondata.KEYWORD_CONDITIONS:
            t.insert("end", "기본 키워드나 조건부 키워드로 이 키워드를 가진 인격입니다. 도감에 등록된 인격과 키워드만 나옵니다.\n", "note")
        for no, sname, ids in groups:
            t.insert("end", f"{sname}\n", "head")
            for pid in ids:
                t.insert("end", persondata.NAMES[pid] + "   ", "pname")
                for i, kw in enumerate(persondata.base_keywords(pid)):
                    t.insert("end", ("  " if i else "") + kw, ("kw_" + kw,) if kw in KW_COLOR else ())
                if cond in persondata.KEYWORD_CONDITIONS:
                    # 키워드 조건 목록에서는 장착 조건을 이름 옆에 바로 보여 준다
                    for c in persondata.CONDITIONAL.get(pid, ()):
                        if c.keyword == cond:
                            self._put_conditional(pid, c, inline=True)
                    t.insert("end", "\n")
                    continue
                t.insert("end", "\n")
                for c in persondata.CONDITIONAL.get(pid, ()):
                    self._put_conditional(pid, c)
        t.configure(state="disabled")
        t.yview_moveto(0)

    def _read_panel(self, w: int, h: int) -> ImageTk.PhotoImage:
        """오른쪽 본문 패널: 둥근 모서리의 짙은 차콜 한 장 + 1px 테두리 (모서리 바깥은 투명)."""
        from PIL import ImageDraw

        key = ("read", w, h)
        if key not in self.px._c:
            k, r = 3, max(6, round(10 * self.s))
            big = Image.new("RGBA", (max(2, w) * k, max(2, h) * k), (0, 0, 0, 0))
            ImageDraw.Draw(big).rounded_rectangle((0, 0, big.width - 1, big.height - 1), radius=r * k,
                                                  fill=tuple(int(READ_PANEL[i:i + 2], 16) for i in (1, 3, 5)) + (255,),
                                                  outline=READ_EDGE + (255,), width=k)
            self.px._c[key] = ImageTk.PhotoImage(big.resize((max(2, w), max(2, h)), Image.LANCZOS))
        return self.px._c[key]

    def _draw_slider(self) -> None:
        """glass_slider_track / glass_slider_fill 을 가로로만 늘리고, 손잡이는 따로 얹는다."""
        cv, px = self.cv, self.px
        cv.delete("slider")
        x1, x2, cy = self._slider
        a = self.glass_level.get() / GLASS_MAX if self.glass.get() else (self.alpha.get() - ALPHA_MIN) / (1.0 - ALPHA_MIN)
        kx = x1 + (x2 - x1) * min(max(a, 0.0), 1.0)
        cv.create_image(round(x1), round(cy), anchor="w", image=px.nine("glass_slider_track", round(x2 - x1), 4), tags=("ctl", "slider"))
        if kx - x1 >= 4:
            cv.create_image(round(x1), round(cy), anchor="w", image=px.nine("glass_slider_fill", round(kx - x1), 4), tags=("ctl", "slider"))
        r = max(16, round(16 * self.s))
        cv.create_image(round(kx), round(cy), image=px.fit("glass_slider_thumb_pressed" if self._sliding else "glass_slider_thumb_normal", r, r), tags=("ctl", "slider"))

    def _in_drop(self, e) -> bool:
        d = getattr(self, "_drop", None)
        return bool(d) and d[0] <= e.x <= d[2] and d[1] <= e.y <= d[3] and self.mode == "gift"

    def _canvas_click(self, e) -> None:
        if not self._in_drop(e):  # 드롭다운 칸 안쪽 클릭은 _open_drop 이 열고 닫는다. 바깥쪽 클릭만 열린 목록을 닫는다
            self._close_popup()
        x1, x2, cy = self._slider
        if abs(e.y - cy) <= 12 * self.s and x1 - 8 <= e.x <= x2 + 8:
            self._sliding = True
            self._slide(e)
            self.cv.bind("<B1-Motion>", self._slide)
            self.cv.bind("<ButtonRelease-1>", self._slide_end)

    def _slide_end(self, _e) -> None:
        self.cv.unbind("<B1-Motion>")
        self._sliding = False
        self._draw_slider()

    def _slide(self, e) -> None:
        x1, x2, _ = self._slider
        a = min(max((e.x - x1) / max(x2 - x1, 1), 0.0), 1.0)
        if self.glass.get():
            self.glass_level.set(round(GLASS_MAX * a, 2))
            self._layout()
        else:
            self.alpha.set(round(ALPHA_MIN + (1.0 - ALPHA_MIN) * a, 2))
            self._draw_slider()
        self._apply()

    def _focus_ring(self, on: bool) -> None:
        self._ring = on
        self.cv.itemconfigure(self._field, image=self.px.nine(self._inp(on), *self._fw))

    # ---------- 키워드 고르기 (둥근 목록) ----------
    def _open_drop(self) -> None:
        if self._popup is not None:
            self._close_popup()
            return
        x1, y1, x2, y2 = self._drop
        found = keywords(self.rows)
        kinds = [k for k in KINDS if k in found]
        kws = [k for k in found if k not in kinds]
        entries = [("전체 보기", ALL, False)]  # (보이는 글, 고르는 값, 제목 줄인가)
        if kinds:
            entries += [("종류", "", True)] + [(k, k, False) for k in kinds]
        if kws:
            entries += [("키워드", "", True)] + [(k, k, False) for k in kws]
        rh = round(34 * self.s)
        pw, ph = round(x2 - x1), rh * len(entries) + 12
        pop = tk.Toplevel(self.win)
        pop.overrideredirect(True)
        pop.attributes("-topmost", True)
        pop.configure(bg=WINDOW)
        pop.geometry(f"{pw}x{ph}+{self.cv.winfo_rootx() + round(x1)}+{self.cv.winfo_rooty() + round(y2) + 4}")
        pc = tk.Canvas(pop, bg=WINDOW, highlightthickness=0, bd=0, width=pw, height=ph)
        pc.pack(fill="both", expand=True)
        self._pop_bg = ImageTk.PhotoImage(SP.nine("glass_panel_compat", pw, ph))
        pc.create_image(0, 0, anchor="nw", image=self._pop_bg)
        lst = GlassList(pc, (FONT, self.fs), row_h=rh, bg=PANEL)
        pc.create_window(5, 6, window=lst, anchor="nw", width=pw - 10, height=ph - 12)
        for label, _v, head in entries:
            lst.insert("end", label, head=head)
        cur = self.kw.get()
        lst.selection_set(next((i for i, (_l, v, h) in enumerate(entries) if not h and v == cur), 0))

        def pick(_e=None):
            sel = lst.curselection()
            if sel and not entries[sel[0]][2]:
                self.kw.set(entries[sel[0]][1])
                self._close_popup()
                self._layout()
                self.refresh()

        lst.bind("<<ListboxSelect>>", pick)
        pop.bind("<Escape>", lambda _e: self._close_popup())
        pop.bind("<FocusOut>", lambda _e: self.win.after(120, self._close_popup))
        self._popup = pop
        pop.focus_force()

    def _close_popup(self) -> None:
        pop, self._popup = self._popup, None
        if pop is not None:
            try:
                pop.destroy()
            except tk.TclError:
                pass

    def _inp(self, focus: bool) -> str:
        return ("glass_input_focus" if focus else "glass_input_normal") + ("_rgba" if self.glass.get() else "_compat")

    def _recolor(self) -> None:
        """유리 효과일 때는 순검정 바탕 (검정 = 유리로 비치는 부분), 아닐 때는 원래 창 색."""
        g = self.glass.get()
        bg = "#000000" if g else WINDOW
        panel, field = (GLASS_PANEL, GLASS_FIELD) if g else (PANEL, FIELD)
        try:
            self.win.configure(bg=bg)
            self.cv.configure(bg=bg)
            self.lb.sfx = "_rgba" if g else "_compat"
            for w in (self.lb, self.sb1):
                w.configure(bg=panel)
            for w in (self.sb2, self.txt):  # 본문 패널은 유리 여부와 상관없이 짙은 차콜
                w.configure(bg=READ_PANEL)
            self.entry.configure(bg=field)
            self.lb._draw()
        except tk.TclError:
            pass

    def _toggle_glass(self) -> None:
        if not self.glass_ok:
            return
        if self.glass.get():
            dwmglass.disable(self.win)
            self.glass.set(False)
            apply_titlebar(self.win)
        elif dwmglass.enable(self.win):
            self.glass.set(True)
        else:  # 켜지 못했으면 원래대로
            dwmglass.disable(self.win)
            apply_titlebar(self.win)
        self._recolor()
        self._layout()
        self._apply()

    def _toggle_top(self) -> None:
        self.top.set(not self.top.get())
        self._layout()
        self._apply()

    def _apply(self, save: bool = True) -> None:
        a = round(min(max(self.alpha.get(), ALPHA_MIN), 1.0), 2)
        glass = self.glass.get()
        try:
            self.win.attributes("-alpha", 1.0 if glass else a)  # 유리 효과일 때는 창 전체 알파를 쓰지 않는다 (글자가 옅어지므로)
            self.win.attributes("-topmost", bool(self.top.get()))
        except tk.TclError:
            pass
        if save and self.on_prefs:
            self.on_prefs(a, bool(self.top.get()))
        if save and self.on_glass:
            self.on_glass(glass, round(self.glass_level.get(), 2))

    def alive(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        self._close_popup()
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self.on_close:
            self.on_close()

    # ---------- 내용 ----------
    def refresh(self) -> None:
        if self.mode != "gift":  # 인격 탭에서는 기프트 목록을 건드리지 않는다 (검색어만 바뀌어 있을 수 있다)
            return
        self.shown = search(self.rows, self._query(), self.kw.get())
        self.lb.delete(0, "end")
        for r in self.shown:
            self.lb.insert("end", *self._label(r))
        self.count.set(f"{len(self.shown)}개")
        self.cv.itemconfigure("count", text=self.count.get())
        if self.shown:
            self.lb.selection_set(0)
        self.show()

    @staticmethod
    def _label(r: dict) -> Tuple[str, str]:
        """목록 한 줄: (왼쪽 '등급 이름', 오른쪽 보조 글 '키워드'). EX 는 등급 대신 EX. 구분 기호(·)는 붙이지 않고 열로 나눈다."""
        tier = "EX" if r.get("kind") == "EX" else ROMAN.get(r["grade"], "")
        return f"{tier} {r['name']}".strip(), r["keyword"] or ""

    def _icon(self, name: str, px: int, keyword: Optional[str] = None) -> Optional[ImageTk.PhotoImage]:
        """상세 글 안에 넣을 작은 그림 (원본 파일은 그대로, 보여 줄 때만 줄인다). 키워드 기프트는 우측 하단에 키워드 표시. 없으면 None."""
        key = (name, px)
        if key not in self._icons:
            ph = None
            try:
                im = self.icon_of(name)
                if im is not None:
                    small = im.convert("RGBA").resize((px, px), Image.LANCZOS)
                    ph = ImageTk.PhotoImage(keywordicons.badge_for(small, keyword or keywordicons.keyword_of(name)))
            except Exception:  # noqa: BLE001
                ph = None
            self._icons[key] = ph
        return self._icons[key]

    def _curse_detail(self, r: dict) -> None:
        """저주 E.G.O 기프트: 저주 효과, 전투 6회 승리 시 바뀌는 기프트(그 효과). 저주가 풀려 얻는 기프트면 어느 저주 기프트에서 오는지."""
        t = self.txt
        if r["effect"]:
            t.insert("end", "효과\n", "head")
            self._effect(r["effect"], r["name"])
            self._status_kw(r)
        by_name = {x["name"]: x for x in self.rows}
        other = by_name.get(r.get("curse_to") or r.get("curse_from") or "")
        if other is None:
            return
        t.insert("end", "저주 해제 후 바뀌는 기프트\n" if r.get("curse_to") else "이 기프트로 바뀌기 전 (저주 상태)\n", "head")
        self._put_icon(other["name"], round(26 * self.s), other["keyword"])
        t.insert("end", f" {ROMAN.get(other['grade'], '')} {other['name']}\n".replace("  ", " "), "kwname")
        if r.get("curse_to") and other["effect"]:
            self._effect(other["effect"], other["name"])
            self._status_kw(other)

    def _status_kw(self, r: dict) -> None:
        """효과 글에 나오는 전용 키워드(상태): 그림 + 이름 + 설명."""
        t = self.txt
        for name, desc in (r.get("kw") or []):
            t.insert("end", "전용 키워드\n", "head") if name == r["kw"][0][0] else None
            ph = self._status_icon(name, round(26 * self.s))
            if ph is not None:
                t.image_create("end", image=ph, align="center", padx=3)
            t.insert("end", name + "\n", "kwname")
            self._body(desc)

    def _status_icon(self, name: str, px: int):
        key = ("status:" + name, px)
        if key not in self._icons:
            ph = None
            try:
                from .stopwatch_assets import asset_path
                im = Image.open(asset_path(f"status_icons/{name}.webp")).convert("RGBA").resize((px, px), Image.LANCZOS)
                ph = ImageTk.PhotoImage(im)
            except Exception:  # noqa: BLE001
                ph = None
            self._icons[key] = ph
        return self._icons[key]

    @staticmethod
    def _limit_text(limit: str) -> str:
        """'호박색 어스름의 시련' 한정  ->  호박색 어스름의 시련 한정 (이름을 감싼 따옴표만 뺀다)."""
        return re.sub(r"'([^'\n]+)'", r"\1", limit or "").strip()

    def _meta_lines(self, r: dict, kind: str) -> List[str]:
        """상세 제목 아래 줄들. 제목에 이미 등급이 있으니 등급은 안 쓴다. 구분 기호(·)로 한 줄에 잇지 않고 줄을 나눈다."""
        out: List[str] = []
        head = r["keyword"] or (kind if kind != "합성" else "")
        if head:
            out.append(head)
        enh = {"가능": "강화 가능", "불가": "강화 불가"}.get(r.get("enh", ""), "")
        if enh:
            out.append(enh)
        if (kind == "특수팩" or r.get("extreme")) and r.get("pack"):
            out.append(f"{r['pack']} 한정")
        elif r.get("pack"):
            out.append(r["pack"])
        if r["limit"]:
            lim = self._limit_text(r["limit"])
            if lim and lim not in out:
                out.append(lim)
        return out

    def _put_packs(self, r: dict) -> None:
        """조합식 바로 밑에 두 열 표: 왼쪽 '획득 팩'(표지 + 이름), 오른쪽 '이 팩에서 얻는 재료'(아이콘 + 이름).
        짝은 순서가 아니라 각 팩의 실제 기프트 목록에 이 재료가 있는지로 정한다. 같은 팩에서 재료 둘을 얻으면 팩 이름은 한 번만 쓴다.
        두 열은 여백(탭)으로만 나누고 구분 기호는 넣지 않는다."""
        groups: Dict[str, Tuple[Optional[Image.Image], List[str]]] = {}
        for name in r["recipe"]:
            try:
                packs = self.pack_of(name) if self.pack_of else []
            except Exception:  # noqa: BLE001
                packs = []
            for pack_name, cover in packs:
                groups.setdefault(pack_name, (cover, []))[1].append(name)
        if not groups:
            return
        t = self.txt
        h = round(40 * self.s)
        pad = round(4 * self.s)
        bold = tkfont.Font(family=FONT, size=self.fs, weight="bold")
        covers: Dict[str, Optional[ImageTk.PhotoImage]] = {}
        left_w = 0
        for pack_name, (cover, _names) in groups.items():
            ph = None
            if cover is not None:
                key = ("pack:" + pack_name, h)
                if key not in self._icons:
                    try:
                        w = max(1, round(cover.width * h / cover.height))
                        self._icons[key] = ImageTk.PhotoImage(cover.convert("RGBA").resize((w, h), Image.LANCZOS))
                    except Exception:  # noqa: BLE001
                        self._icons[key] = None
                ph = self._icons[key]
            covers[pack_name] = ph
            left_w = max(left_w, (ph.width() + 2 * pad if ph is not None else 0) + bold.measure(pack_name))
        colx = left_w + round(32 * self.s)  # 오른쪽 열이 시작하는 x (두 열 사이 여백)
        t.tag_configure("packrow", tabs=(str(colx),), tabstyle="tabular")
        start = t.index("end-1c")
        t.insert("end", "획득 팩\t이 팩에서 얻는 재료\n", ("packhead", "packrow"))
        for pack_name, (_cover, names) in groups.items():
            ph = covers[pack_name]
            if ph is not None:
                t.image_create("end", image=ph, align="center", padx=pad)
            t.insert("end", pack_name, ("packname", "packrow"))
            for k, name in enumerate(names):
                t.insert("end", "\t" if k == 0 else "\n\t", "packrow")
                self._put_icon(name, round(26 * self.s))
                t.insert("end", " " + name, "packrow")
            t.insert("end", "\n", "packrow")
        t.tag_add("packrow", start, "end-1c")  # 줄 첫 글자가 그림이어도 탭 위치가 모든 줄에 똑같이 적용되도록 표 전체에 건다

    def _put_icon(self, name: str, px: int, keyword: Optional[str] = None) -> None:
        ph = self._icon(name, px, keyword)
        if ph is not None:
            self.txt.image_create("end", image=ph, align="center", padx=3)

    def _put_combos(self, r: dict) -> None:
        """'함께 쓰는 조합'(여러 기프트)과 '15층 범용 추천'(기프트 하나): 이름 한 줄만 보이고, 누르면 펼쳐진다. 없는 기프트는 항목 전체를 숨긴다."""
        combos = giftcombos.combos_of(r["name"])
        if not combos:
            return
        t = self.txt
        self._combo_cur = combos
        for head, group in (("함께 쓰는 조합", [i for i, c in enumerate(combos) if not c.single]),
                            ("15층 범용 추천", [i for i, c in enumerate(combos) if c.single])):
            if not group:
                continue
            t.insert("end", head + "\n", "head")
            for i in group:
                c = combos[i]
                opened = (self._stage_gift, c.title) in self._combo_open
                tg = f"cmb{i}"
                t.insert("end", ("▾ " if opened else "▸ ") + c.title, ("link", "cmb", tg))
                t.tag_bind(tg, "<Button-1>", lambda _e, i=i: self._combo_toggle(i))
                t.tag_bind(tg, "<Enter>", lambda _e: t.configure(cursor="hand2"))
                t.tag_bind(tg, "<Leave>", lambda _e: t.configure(cursor="arrow"))
                t.insert("end", f"  {c.keyword}\n", ("meta", "kw_" + c.keyword) if c.keyword in KW_COLOR else "meta")
                if not opened:
                    continue
                if c.single:
                    t.insert("end", "적용 대상  ", "kwname")
                    t.insert("end", c.target + "\n", "eff")
                    self._body(c.reason)
                    continue
                for k, (g, two) in enumerate(c.gifts):
                    self._combo_gift(i, f"g{k}", g, two)
                for _l in c.effects:
                    t.insert("end", _l + "\n", "eff")
                if c.extras:
                    t.insert("end", "추가로 챙기기\n", "kwname")
                    for k, (g, text, two) in enumerate(c.extras):
                        self._combo_gift(i, f"x{k}", g, two, " \u2014 " + text)

    def _combo_gift(self, i: int, sub: str, name: str, two: bool, tail: str = "") -> None:
        """조합 안의 기프트 한 줄: 도감 아이콘 + 이름 (누르면 그 기프트 상세), 2강이 명시된 것만 이름 옆에 2강."""
        t = self.txt
        row = next((x for x in self.rows if x["name"] == name), None)
        self._put_icon(name, round(24 * self.s), row["keyword"] if row else None)
        tg = f"cg{i}_{sub}"
        t.insert("end", " " + name, ("link", tg))
        t.tag_bind(tg, "<Button-1>", lambda _e, n=name: self._goto_gift(n))
        t.tag_bind(tg, "<Enter>", lambda _e: t.configure(cursor="hand2"))
        t.tag_bind(tg, "<Leave>", lambda _e: t.configure(cursor="arrow"))
        if two:
            t.insert("end", " 2강", "meta")
        t.insert("end", tail + "\n", "eff" if tail else "meta")

    def _combo_toggle(self, i: int) -> None:
        c = self._combo_cur[i]
        k = (self._stage_gift, c.title)
        self._combo_open.symmetric_difference_update({k})
        try:
            top = self.txt.yview()[0]
        except tk.TclError:
            top = 0.0
        self.show()
        self.txt.yview_moveto(top)

    def _goto_gift(self, name: str) -> None:
        """조합 안 기프트를 눌렀을 때: 필터를 전체로 두고 그 기프트를 목록에서 골라 상세를 연다."""
        self.kw.set(ALL)
        self.q.set(name)
        self._q_refresh()
        for j, x in enumerate(self.shown):
            if x["name"] == name:
                self.lb.selection_clear(0, "end")
                self.lb.selection_set(j)
                self.show()
                return

    def _effect(self, text: str, key: str = "") -> None:
        """효과 본문. 강화 단계(기본 / 1강화 / 2강화)가 둘 이상이면 선택 탭을 달고 고른 단계의 본문만 보여 준다. 처음에는 기본."""
        stages = effectstages.split_stages(text)
        if not stages:
            self._body(effectstages.plain_text(text))
            return
        t = self.txt
        n = self._blk
        self._blk += 1
        self._stage_data[n] = (key, stages)
        for i, (label, _body) in enumerate(stages):
            tg = f"stab{n}_{i}"
            t.insert("end", f" {label} ", ("stab", tg))
            t.tag_bind(tg, "<Button-1>", lambda _e, n=n, i=i: self._stage_pick(n, i))
            t.tag_bind(tg, "<Enter>", lambda _e: t.configure(cursor="hand2"))
            t.tag_bind(tg, "<Leave>", lambda _e: t.configure(cursor="arrow"))
            t.insert("end", "  ", "stab")
        t.insert("end", "\n", "stab")
        t.mark_set("sbi", "end-1c")
        self._stage_fill(n, self._stage_idx.get((self._stage_gift, key), 0))

    def _stage_fill(self, n: int, i: int) -> None:
        key, stages = self._stage_data[n]
        i = i if 0 <= i < len(stages) else 0
        self._stage_idx[(self._stage_gift, key)] = i
        t = self.txt
        for j in range(len(stages)):
            t.tag_configure(f"stab{n}_{j}", **(self._STAB_ON if j == i else self._STAB_OFF))
        tag = f"sbody{n}"
        for p in stages[i][1].split("\n"):  # 문단 처리는 _body 와 같다
            if p.strip():
                t.insert("sbi", p.strip() + "\n", ("eff", tag))

    def _stage_pick(self, n: int, i: int) -> None:
        """탭을 바꾸면 효과 본문만 바꾼다 (제목, 아래 섹션, 스크롤 위치는 그대로)."""
        t = self.txt
        if n not in self._stage_data:
            return
        t.configure(state="normal")
        r = t.tag_ranges(f"sbody{n}")
        if r:
            t.mark_set("sbi", r[0])
            t.delete(r[0], r[-1])
        self._stage_fill(n, i)
        t.configure(state="disabled")

    def _body(self, text: str, tag: str = "") -> None:
        """문단 사이는 좁게 (위키 글의 빈 줄을 작은 틈으로 바꾼다)."""
        for p in text.split("\n"):  # 글 원문은 그대로, 문단 사이 간격만 태그로 준다
            if p.strip():
                self.txt.insert("end", p.strip() + "\n", tag or "eff")

    def show(self) -> None:
        if self.mode == "persona":
            self._show_persona()
            return
        sel = self.lb.curselection()
        t = self.txt
        t.configure(state="normal")
        t.delete("1.0", "end")
        if not sel or sel[0] >= len(self.shown):
            t.insert("end", "맞는 기프트가 없어요", "meta")
            t.configure(state="disabled")
            return
        r = self.shown[sel[0]]
        if r["name"] != self._stage_gift:  # 다른 기프트로 넘어가면 단계 선택은 처음(기본)부터
            self._stage_gift, self._stage_idx = r["name"], {}
            self._combo_open = set()
        self._blk, self._stage_data = 0, {}
        self._put_icon(r["name"], round(44 * self.s), r["keyword"])
        kind = r.get("kind", "합성")
        tier = "EX" if kind == "EX" else ROMAN.get(r["grade"], "")
        t.insert("end", f"{tier} {r['name']}\n".lstrip(), "title")
        for line in self._meta_lines(r, kind):  # 제목(등급 이름) 아래: 키워드만, 강화 여부, 팩 한정은 각각 따로 한 줄
            t.insert("end", line + "\n", ("meta", "kw_" + line) if line in KW_COLOR else "meta")
        fc = persondata.formation_condition(r.get("effect") or "")
        if fc:  # 편성 조건 (인격 목록이 아직 없는 키워드여도 조건은 먼저 보여 준다). 편성 제한이 없는 기프트에서는 숨긴다
            t.insert("end", f"편성 조건: {fc[0]} 인격 {fc[1]}명 이상\n", "fcond")
        if self._gift_persona_cond(r):  # 이 기프트가 세는 인격 조건이 있으면 바로 볼 수 있게 (편성 조건 바로 아래)
            t.insert("end", "조건에 맞는 인격 보기\n", ("link", "persona_link"))
        if kind == "히든":  # 조합식 없이 효과만
            t.insert("end", "효과\n", "head")
            self._effect(r["effect"] or "-", r["name"])
            self._put_combos(r)
            t.configure(state="disabled")
            t.yview_moveto(0)
            return
        if kind in ("특수팩", "일반", "EX") and r["effect"] and not (r.get("curse_to") or r.get("curse_from")):  # 효과 글이 있는 팩 기프트
            t.insert("end", "효과\n", "head")
            self._effect(r["effect"], r["name"])
            self._status_kw(r)
        if kind != "합성" and (r.get("curse_to") or r.get("curse_from")):  # 저주 기프트: 효과 + 저주 해제 전/후
            self._curse_detail(r)
        if kind != "합성":  # 효과·조합식이 없는 기프트: 이 기프트가 재료로 들어가는 합성 기프트를 알려 준다
            self._put_combos(r)
            users = used_in(r["name"], self.rows)
            if users:  # 사용처가 없으면 섹션째 숨긴다 (효과 설명에서 끝난다)
                t.insert("end", "합성 재료로 쓰이는 곳\n", "head")
                for u in users:
                    self._put_icon(u["name"], round(26 * self.s), u["keyword"])
                    t.insert("end", f"{ROMAN.get(u['grade'], '')} {u['name']}\n")
            t.configure(state="disabled")
            t.yview_moveto(0)
            return
        t.insert("end", "조합식\n", "head")
        if r["recipe"]:
            kw_of = {x["name"]: x["keyword"] for x in self.rows}
            for kind, piece in recipe_tokens(r, self.rows):
                if kind == "name":
                    self._put_icon(piece, round(26 * self.s), kw_of.get(piece))  # 재료가 합성 기프트면 그 키워드 (아니면 이름으로 찾은 키워드)
                t.insert("end", piece)
            t.insert("end", "\n")
            self._put_packs(r)
        else:
            t.insert("end", "조합식 없음 (직접 얻거나 강화 상점에서 합성)\n")
        t.insert("end", "효과\n", "head")
        self._effect(r["effect"] or "-", r["name"])
        if r["kw"]:
            t.insert("end", "전용 키워드\n", "head")
            for name, desc in r["kw"]:
                t.insert("end", name + "  ", "kwname")
                t.insert("end", desc.replace("\n", "  ") + "\n")
        self._put_combos(r)
        t.configure(state="disabled")
        t.yview_moveto(0)
