"""프로그램 테마: 미니멀 데스크톱 (어두운 웜그레이 + 채도 낮은 샴페인 골드 포인트).

광택 · 그림자 · 발광 없이 단색 면과 1px 얇은 선만 쓰고, 모서리는 6~10px 로 통일한다.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Optional

BG = "#141312"  # bg
PANEL = "#1b1917"  # panel
PANEL2 = "#24211e"  # surface
BTN = "#24211e"
HOVER = "#2c2823"  # hover
EDGE = "#38342f"  # edge
LINE = "#38342f"  # divider.png 와 같은 색
TAN = "#706349"  # edge_active
GOLD = "#b8a172"  # accent
GOLD_HI = "#c8b385"  # accent_hover
SELECT = "#3b3428"  # selection
TRACK = "#49453f"
IVORY = "#e6e1d7"
DARK = "#171410"  # text_dark
RED = "#c9715b"
TEXT = "#e6e1d7"
READ = "#f3eedf"  # 플레이 중 읽는 글자(최근·최고 기록, 자동 시작 체크, 슬라이더 값): 세피아 바탕에서 더 밝은 아이보리
MUTED = "#969085"
FONT = "Malgun Gothic"

_IMGS: list = []  # ttk 요소 그림이 지워지지 않게 붙잡아 둔다


def _bg_of(master) -> str:
    try:
        return str(master.cget("bg"))
    except (tk.TclError, AttributeError):
        return BG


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
    s.configure("TCombobox", fieldbackground=BTN, background=BTN, foreground=TEXT, arrowcolor=GOLD,
                bordercolor=EDGE, lightcolor=BTN, darkcolor=BTN, selectbackground=BTN, selectforeground=TEXT, padding=4)
    s.map("TCombobox", fieldbackground=[("readonly", BTN)], foreground=[("readonly", TEXT)],
          selectbackground=[("readonly", BTN)], selectforeground=[("readonly", TEXT)],
          bordercolor=[("focus", TAN), ("active", TAN)])
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", SELECT)
    root.option_add("*TCombobox*Listbox.selectForeground", TEXT)
    s.configure("TLabel", background=BG, foreground=TEXT)
    s.configure("Muted.TLabel", background=BG, foreground=MUTED)
    s.configure("Value.TLabel", background=BG, foreground=READ)
    s.configure("Section.TLabel", background=BG, foreground=GOLD)
    s.configure("Card.TLabel", background=PANEL, foreground=TEXT)
    s.configure("CardMuted.TLabel", background=PANEL, foreground=MUTED)
    _brass_elements(s)
    for name in ("TRadiobutton", "TCheckbutton"):
        s.configure(
            name, background=BG, foreground=TEXT, indicatorbackground=BTN, indicatorforeground=BG,
            indicatorcolor=BTN, bordercolor=TAN, indicatormargin=(2, 2, 8, 2),
        )
        s.map(
            name,
            background=[("active", BG)],
            foreground=[("active", GOLD)],
            indicatorbackground=[("selected", GOLD), ("active", HOVER)],
            indicatorcolor=[("selected", GOLD), ("active", HOVER)],
        )
    return s


def _brass_elements(s: ttk.Style) -> None:
    """슬라이더와 스크롤바를 얇은 미니멀 모양으로 바꾼다 (ttk 요소). 실패하면 색만 바꾼 기본 모양으로 둔다."""
    from PIL import ImageTk

    from . import glassskin as GS

    s.configure("Horizontal.TScale", background=BG, troughcolor=BG, bordercolor=BG, lightcolor=BG, darkcolor=BG)
    s.configure("Vertical.TScrollbar", background=EDGE, troughcolor=PANEL, bordercolor=PANEL, arrowcolor=TEXT, lightcolor=EDGE, darkcolor=EDGE)
    try:
        trough = ImageTk.PhotoImage(GS.trough_skin(48, 16))
        knob, knob_hot = ImageTk.PhotoImage(GS.knob_skin(16, False)), ImageTk.PhotoImage(GS.knob_skin(16, True))
        _IMGS.extend([trough, knob, knob_hot])
        s.element_create("Brass.Scale.trough", "image", trough, border=(8, 0, 8, 0), sticky="ew")
        s.element_create("Brass.Scale.slider", "image", knob, ("active", knob_hot), ("pressed", knob_hot))
        s.layout("Horizontal.TScale", [("Brass.Scale.trough", {"sticky": "nswe", "children": [("Brass.Scale.slider", {"side": "left", "sticky": ""})]})])
        vt = ImageTk.PhotoImage(GS.vtrough_skin(8, 30))
        th, th_hot = ImageTk.PhotoImage(GS.thumb_skin(8, 40, False)), ImageTk.PhotoImage(GS.thumb_skin(8, 40, True))
        _IMGS.extend([vt, th, th_hot])
        s.element_create("Brass.Vscroll.trough", "image", vt, border=(0, 6, 0, 6), sticky="ns")
        s.element_create("Brass.Vscroll.thumb", "image", th, ("active", th_hot), ("pressed", th_hot), border=(0, 8, 0, 8), sticky="ns")
        s.layout("Vertical.TScrollbar", [("Brass.Vscroll.trough", {"sticky": "ns", "children": [("Brass.Vscroll.thumb", {"expand": "1", "sticky": "nswe"})]})])
    except (tk.TclError, ImportError, ValueError):
        s.map("Horizontal.TScale", background=[("active", TAN), ("pressed", TAN)])
        s.map("Vertical.TScrollbar", background=[("active", GOLD)])


class LimButton(tk.Button):
    """어두운 갈색 유리 버튼 (모서리 7px · 1px 황동 테두리 · 위쪽 반사광).
    마우스를 올리면 면과 테두리가 밝아지고, 누르면 안쪽 그림자가 생긴다.
    accent=True 는 황금 글자 + 밝은 테두리, primary=True 는 황금 그라데이션 + 짙은 갈색 글자(새 판 시작 같은 주요 버튼).
    tk.Button 이라서 text / state / command / invoke 는 그대로 쓰고, 면 그림은 크기에 맞춰 알아서 다시 그린다."""

    R = 8

    def __init__(self, master, text: str, command, accent: bool = False, primary: bool = False):
        self._accent, self._primary = accent, primary
        self._padx, self._pady = 10, 7
        self._hover = self._press = False
        self._icon = None  # (이름, 크기, 색)
        self._photo = None
        self._size = (0, 0)
        bg = _bg_of(master)
        fg = DARK if primary else (GOLD if accent else TEXT)
        super().__init__(
            master, text=text, command=command, bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
            disabledforeground=MUTED, relief="flat", bd=0, highlightthickness=0, cursor="hand2",
            compound="center", padx=0, pady=0, takefocus=1,
        )
        self._mine = True
        self.bind("<Enter>", lambda _e: self._set_hover(True), add="+")
        self.bind("<Leave>", lambda _e: self._set_hover(False), add="+")
        self.bind("<ButtonPress-1>", lambda _e: self._set_press(True), add="+")
        self.bind("<ButtonRelease-1>", lambda _e: self._set_press(False), add="+")
        self.bind("<Configure>", self._on_configure, add="+")
        self.bind("<space>", lambda _e: self.invoke(), add="+")
        self.bind("<Return>", lambda _e: self.invoke(), add="+")
        self._fit()

    # ---- 옵션 가로채기: 안쪽 여백은 직접 계산하고, 바뀌면 면 그림을 다시 만든다 ----
    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
            cnf = None
        if cnf is not None or not getattr(self, "_mine", False) or not kw:
            return super().configure(cnf, **kw)
        refit = False
        if "padx" in kw:
            self._padx = int(kw.pop("padx"))
            refit = True
        if "pady" in kw:
            self._pady = int(kw.pop("pady"))
            refit = True
        if "highlightbackground" in kw or "activebackground" in kw or "bd" in kw or "relief" in kw:
            for k in ("highlightbackground", "activebackground", "bd", "relief"):
                kw.pop(k, None)  # 면 그림이 정하므로 무시
        if "bg" in kw or "background" in kw:
            kw.pop("bg", None)
            kw.pop("background", None)
        if "fg" in kw or "foreground" in kw:
            fg = kw.get("fg", kw.get("foreground"))
            kw["activeforeground"] = fg
        res = super().configure(**kw) if kw else None
        if refit or any(k in kw for k in ("text", "font")):
            self._fit()
        elif "state" in kw:
            self._render()
        return res

    config = configure

    def __setitem__(self, key, value):
        self.configure(**{key: value})

    # ---- 크기 · 그림 ----
    def _content(self):
        if self._icon:
            return self._icon[1], self._icon[1]
        import tkinter.font as tkfont

        try:
            f = tkfont.Font(font=str(self.cget("font")))
        except tk.TclError:
            f = tkfont.nametofont("TkDefaultFont")
        lines = str(self.cget("text")).split("\n") or [""]
        return max(f.measure(x) for x in lines), f.metrics("linespace") * len(lines)

    def _fit(self) -> None:
        cw, ch = self._content()
        w, h = cw + 2 * self._padx + 2, ch + 2 * self._pady + 2
        tk.Button.configure(self, width=w, height=h)  # 그림이 있을 때는 픽셀 단위
        self._size = (w, h)
        self._render()

    def set_accent(self, accent: bool) -> None:
        """주 버튼(황금 글자 + 밝은 테두리) ↔ 보조 버튼 전환."""
        if self._primary or accent == self._accent:
            return
        self._accent = accent
        fg = GOLD if accent else TEXT
        tk.Button.configure(self, fg=fg, activeforeground=fg)
        self._render()

    def _variant(self) -> str:
        return "primary" if self._primary else ("accent" if self._accent else "normal")

    def _state_key(self) -> str:
        if str(self.cget("state")) == "disabled":
            return "disabled"
        if self._press:
            return "pressed"
        return "hover" if self._hover else "idle"

    def _render(self) -> None:
        from PIL import ImageTk

        from . import glassskin as GS

        w, h = self._size
        self._photo = ImageTk.PhotoImage(GS.button_skin(w, h, self._variant(), self._state_key(), self.R, self._icon))
        tk.Button.configure(self, image=self._photo)

    def _on_configure(self, e) -> None:
        if e.width > 8 and e.height > 8 and (e.width, e.height) != self._size:
            self._size = (e.width, e.height)  # 칸이 늘어나면 면을 그 크기로 다시 그린다
            self._render()

    def _set_hover(self, on: bool) -> None:
        self._hover = on
        if not on:
            self._press = False
        self._render()

    def _set_press(self, on: bool) -> None:
        self._press = on
        self._render()


class SlotButton(tk.Canvas):
    """한 줄 버튼: [아이콘] 층 번호 · 이름 ................ ▾ . 면(배경·테두리)과 내용(아이콘·글자·화살표)을 따로 그린다.
    마우스를 올리거나 누르면 면 그림만 바뀌고, 아이콘 · 층 번호 · 이름 · 화살표는 같은 자리에 그대로 있다
    (LimButton 은 면 그림을 button 의 image 로 쓰기 때문에 거기에 아이콘을 얹으면 서로 덮어썼다).
    버튼 어디를 눌러도 command 가 불린다. 화살표는 오른쪽 끝에 고정한다."""

    R = 8

    def __init__(self, master, command, icon_w: int = 28, pad: int = 8):
        bg = _bg_of(master)
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, cursor="hand2", takefocus=1)
        self._cmd = command
        self._state = "normal"
        self._hover = self._press = False
        self._floor, self._label, self._icon = "", "", None
        self._fg = TEXT
        self._arrow = True
        self._icon_w, self._pad = icon_w, pad
        self._skins: dict = {}
        self._font = None
        self.bind("<Configure>", lambda _e: self._draw(), add="+")
        self.bind("<Enter>", lambda _e: self._set(hover=True), add="+")
        self.bind("<Leave>", lambda _e: self._set(hover=False, press=False), add="+")
        self.bind("<ButtonPress-1>", lambda _e: self._set(press=True), add="+")
        self.bind("<ButtonRelease-1>", self._release, add="+")
        self.bind("<space>", lambda _e: self.invoke(), add="+")
        self.bind("<Return>", lambda _e: self.invoke(), add="+")
        self._fit()

    # ---- tk 위젯처럼 쓰는 부분 (state 는 cget / configure 로) ----
    def cget(self, key):
        if key == "state":
            return self._state
        return super().cget(key)

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
            cnf = None
        mine = {}
        for k in ("state", "fg", "foreground"):
            if k in kw:
                mine[k] = kw.pop(k)
        if "state" in mine:
            self._state = str(mine["state"])
        if "fg" in mine or "foreground" in mine:
            self._fg = mine.get("fg", mine.get("foreground"))
        res = super().configure(cnf, **kw) if (kw or cnf is not None) else None
        if mine:
            self._draw()
        return res

    config = configure

    def set(self, floor: str, label: str, icon=None, fg: str = TEXT, state: str = "normal", arrow: bool = True) -> None:
        """내용을 한 번에 바꾼다. icon 은 PhotoImage (없으면 아이콘 칸만 비워 둔다)."""
        self._floor, self._label, self._icon, self._fg, self._arrow = floor, label, icon, fg, arrow
        self._state = state
        self._draw()

    def invoke(self) -> None:
        if self._state != "disabled" and self._cmd:
            self._cmd()

    # ---- 크기 · 그림 ----
    def _fit(self) -> None:
        import tkinter.font as tkfont

        f = self._font = tkfont.nametofont("TkDefaultFont")
        h = max(f.metrics("linespace") + 14, self._icon_w + 10)
        super().configure(height=h, width=120)

    def _set(self, hover=None, press=None) -> None:
        if hover is not None:
            self._hover = hover
        if press is not None:
            self._press = press
        self._draw()

    def _release(self, e) -> None:
        was = self._press
        self._press = False
        self._draw()
        if was and 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height():
            self.invoke()

    def _skin(self, w: int, h: int):
        from PIL import ImageTk

        from . import skinpng as SP

        st = "disabled" if self._state == "disabled" else ("pressed" if self._press else ("hover" if self._hover else "normal"))
        key = (st, w, h)
        if key not in self._skins:
            self._skins[key] = ImageTk.PhotoImage(SP.nine("button_" + st, w, h))
        return self._skins[key]

    def _draw(self) -> None:
        import tkinter.font as tkfont

        w, h = self.winfo_width(), self.winfo_height()
        if w < 20 or h < 10:
            return
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self._skin(w, h))  # 면: 여기만 상태에 따라 바뀐다
        f = tkfont.nametofont("TkDefaultFont")
        fg = MUTED if self._state == "disabled" else self._fg
        x = self._pad + 2
        cy = h // 2
        ax = w - self._pad - 12  # 화살표 칸 (오른쪽 끝 고정)
        if self._icon is not None:
            self.create_image(x + self._icon_w // 2, cy, image=self._icon)
        x += self._icon_w + 8
        if self._floor:
            self.create_text(x, cy, text=self._floor, anchor="w", fill=fg, font=f)
            x += max(f.measure("10층"), f.measure(self._floor)) + 10  # 층 번호 칸 너비를 고정해서 이름 시작 위치가 층마다 같다
        room = max(10, (ax - 10 if self._arrow else w - self._pad) - x)
        text = self._label
        if f.measure(text) > room:
            while text and f.measure(text + "…") > room:
                text = text[:-1]
            text = text.rstrip() + "…"
        self.create_text(x, cy, text=text, anchor="w", fill=fg, font=f)
        if self._arrow and self._state != "disabled":
            c = GOLD if not self._hover else GOLD_HI
            self.create_polygon(ax - 5, cy - 2, ax + 5, cy - 2, ax, cy + 4, fill=c, outline=c)


def inside(w, container) -> bool:
    """w 가 container 안(자기 자신 포함)에 있는가. 경로 문자열 접두사 비교는 .!vscroll 과 .!vscroll2 를 헷갈리므로 경계까지 본다."""
    a, c = str(w), str(container)
    return a == c or a.startswith(c + ".")


def pointer_widget(e):
    """휠 이벤트의 마우스 포인터 아래 위젯. (Windows Tk 는 이벤트를 초점 위젯에 보내므로 e.widget 은 포인터 아래가 아닐 수 있다.)"""
    try:
        w = e.widget.winfo_containing(e.x_root, e.y_root)
    except (tk.TclError, AttributeError, KeyError):
        w = None
    return w if w is not None else getattr(e, "widget", None)


_OWN_WHEEL = ("Listbox", "Text", "TCombobox", "Treeview", "ComboboxPopdown")


def wheel_taken(w) -> bool:
    """이 위젯이 휠을 스스로 쓰는가 (목록·글 상자·콤보 · 값을 휠로 바꾸는 칸(wheel_owner) · 안쪽에서 따로 스크롤되는 캔버스).
    버튼·체크박스·글·슬라이더(캔버스로 그린 것 포함) 위에서는 False -> 바깥 스크롤 칸이 휠을 받는다."""
    cur = w
    while cur is not None:
        try:
            if getattr(cur, "wheel_owner", False) or cur.winfo_class() in _OWN_WHEEL or "popdown" in str(cur):
                return True
            cur = cur.master
        except (tk.TclError, AttributeError):
            return False
    return False


def unbind_all_one(widget, sequence: str, funcid: str) -> None:
    """bind_all 로 건 핸들러 하나(funcid)만 뺀다. unbind_all(sequence) 은 앱 전체의 같은 이벤트 핸들러를 전부 지워서 다른 스크롤 칸의 휠이 죽는다."""
    try:
        cur = str(widget.tk.call("bind", "all", sequence))
        keep = "\n".join(line for line in cur.split("\n") if funcid not in line)
        widget.tk.call("bind", "all", sequence, keep)
        widget.deletecommand(funcid)
    except tk.TclError:
        pass


class VScroll(tk.Frame):
    """세로 스크롤이 되는 칸. 내용은 .inner 에 넣는다.

    * 내용이 칸보다 짧으면 예전처럼 내용 크기 그대로 (스크롤 막대 없음)
    * 내용이 max_height() 보다 길어지면 그 높이까지만 커지고, 넘치는 부분은 마우스 휠 / 오른쪽 막대로 본다
    * 스크롤 막대는 오른쪽 가장자리에 겹쳐서 보여 줘서, 막대가 생겨도 창 너비가 변하지 않는다."""

    SB = 12

    def __init__(self, master, bg: str, max_height=None, inner_bg=None):
        super().__init__(master, bg=bg, highlightthickness=0, bd=0)
        self.max_height = max_height
        self.cv = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, width=1, height=1)
        self.cv.pack(fill="both", expand=True)
        self.inner = tk.Frame(self.cv, bg=inner_bg) if inner_bg else ttk.Frame(self.cv)
        self._win = self.cv.create_window(0, 0, window=self.inner, anchor="nw")
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=self.sb.set)
        self._scrollable = False
        self.child_scrolls: list = []  # 이 칸 안쪽에서 따로 스크롤되는 칸: 그 위에서는 이 칸이 휠을 가로채지 않는다
        self._last = (0, 0, 0)
        self.inner.bind("<Configure>", lambda _e: self.after_idle(self.sync))
        self.cv.bind("<Configure>", lambda _e: self.after_idle(self.sync))
        self.bind_all("<MouseWheel>", self._wheel, add="+")

    def sync(self) -> None:
        try:
            ih, iw = self.inner.winfo_reqheight(), self.inner.winfo_reqwidth()
            cap = self.max_height() if self.max_height else 10 ** 6
            want = max(1, min(ih, cap))
            if int(self.cv.winfo_reqheight()) != want:
                self.cv.configure(height=want)
            if int(self.cv.winfo_reqwidth()) != iw:
                self.cv.configure(width=iw)
            ch, cw = self.cv.winfo_height(), self.cv.winfo_width()
            scrollable = ih > ch + 1 and ch > 1
            width = max(10, cw - (self.SB if scrollable else 0))
            if (ih, width, scrollable) != self._last:
                self._last = (ih, width, scrollable)
                self.cv.itemconfigure(self._win, width=width)
                self.cv.configure(scrollregion=(0, 0, width, ih))
            if scrollable != self._scrollable:
                self._scrollable = scrollable
                if scrollable:
                    self.sb.place(relx=1.0, rely=0, relheight=1.0, anchor="ne", width=self.SB)
                else:
                    self.sb.place_forget()
                    self.cv.yview_moveto(0)
        except tk.TclError:
            pass

    def _wheel(self, e) -> None:
        if not self._scrollable:
            return
        w = pointer_widget(e)  # Windows 는 휠을 마우스 아래가 아니라 키보드 초점이 있는 위젯에 보낸다 -> 포인터 아래 위젯으로 따로 찾는다
        if w is None or not inside(w, self) or not self.winfo_ismapped():
            return
        if any(getattr(c, "_scrollable", False) and inside(w, c) for c in self.child_scrolls):
            return
        if wheel_taken(w):
            return
        self.cv.yview_scroll(-1 if e.delta > 0 else 1, "units")


class IconTextButton(tk.Canvas):
    """아이콘 + 글자 버튼 (제목 줄의 '기프트 도감'). 면은 LimButton 과 같은 에셋, 아이콘은 에셋 그림을 비율 그대로 줄여 쓴다.
    아이콘 16~18 · 글자와 간격 6 · 9-slice 없음 (GPT 에셋 가이드). 마우스를 올리면 밝아지고, 누르면 눌린 면."""

    R = 8
    GAP = 6

    def __init__(self, master, text: str, command, icon: str, font):
        super().__init__(master, bg=_bg_of(master), highlightthickness=0, bd=0, cursor="hand2", takefocus=1)
        self.text, self.command, self.icon, self.font = text, command, icon, font
        self._hot = self._press = False
        self._photo = None
        self._isize = 18
        self._pad = (12, 6)
        self.bind("<Enter>", lambda _e: self._set(hover=True), add="+")
        self.bind("<Leave>", lambda _e: self._set(hover=False, press=False), add="+")
        self.bind("<ButtonPress-1>", lambda _e: self._set(press=True), add="+")
        self.bind("<ButtonRelease-1>", self._release, add="+")
        self.bind("<space>", lambda _e: self.invoke(), add="+")
        self.bind("<Return>", lambda _e: self.invoke(), add="+")
        self.set_font(font)

    def set_font(self, font) -> None:
        self.font = font
        ls = font.metrics("linespace")
        self._isize = max(16, min(18, round(ls * 0.95)))
        tw = font.measure(self.text)
        px, py = self._pad
        self._bw = px + self._isize + self.GAP + tw + px
        self._bh = max(ls, self._isize) + 2 * py
        self.configure(width=self._bw, height=self._bh)
        self._draw()

    def invoke(self) -> None:
        self.command()

    def _set(self, hover=None, press=None) -> None:
        if hover is not None:
            self._hot = hover
        if press is not None:
            self._press = press
        self._draw()

    def _release(self, e) -> None:
        was = self._press
        self._set(press=False)
        if was and 0 <= e.x <= self._bw and 0 <= e.y <= self._bh:
            self.command()

    def _draw(self) -> None:
        from PIL import ImageTk

        from . import glassskin as GS

        self.delete("all")
        state = "pressed" if self._press else ("hover" if self._hot else "idle")
        self._photo = ImageTk.PhotoImage(GS.button_skin(self._bw, self._bh, "normal", state, self.R, None))
        self.create_image(0, 0, anchor="nw", image=self._photo)
        px = self._pad[0]
        self._icon_photo = ImageTk.PhotoImage(GS.icon_image(self.icon, self._isize, GOLD))
        self.create_image(px, self._bh // 2, anchor="w", image=self._icon_photo)
        self.create_text(px + self._isize + self.GAP, self._bh // 2, text=self.text, anchor="w", fill=TEXT, font=self.font)


class IconButton(LimButton):
    """글자 대신 ▶ ⏸ ■ ↺ 그림이 들어가는 버튼. 마우스를 올리면 설명이 뜬다."""

    def __init__(self, master, icon: str, command, tip: str, accent: bool = False):
        super().__init__(master, "", command, accent=accent)
        self.icon, self.tip, self._isize = icon, tip, 20
        self._tipwin = None
        self.set_icon(icon)
        self.bind("<Enter>", self._enter, add="+")
        self.bind("<Leave>", self._leave, add="+")
        self.bind("<ButtonPress>", self._leave, add="+")

    def set_icon(self, icon: str, tip: str = "") -> None:
        self.icon = icon
        if tip:
            self.tip = tip
        self._icon = (icon, self._isize, GOLD if self._accent else TEXT)
        self._fit()

    def set_size(self, size: int) -> None:
        self._isize = max(10, int(size))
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
                 highlightbackground=TAN, padx=6, pady=2).pack()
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


class Check(tk.Checkbutton):
    """황동 유리 체크박스 (tk.Checkbutton 과 같은 옵션). 체크하면 황금색 칸 + 짙은 갈색 ✓."""

    def __init__(self, master, **kw):
        import tkinter.font as tkfont

        from PIL import ImageTk

        from . import glassskin as GS

        bg = kw.get("bg", _bg_of(master))
        try:
            size = max(18, round(tkfont.nametofont("TkDefaultFont").metrics("linespace") * 1.0))
        except tk.TclError:
            size = 16
        self._imgs = {(c, h): ImageTk.PhotoImage(GS.check_skin(size, c, h, bg)) for c in (False, True) for h in (False, True)}
        kw.update(bg=bg, selectcolor=bg, activebackground=bg, indicatoron=False, image=self._imgs[(False, False)],
                  selectimage=self._imgs[(True, False)], compound="left", relief="flat", overrelief="flat", offrelief="flat",
                  bd=0, highlightthickness=0, borderwidth=0)
        kw.setdefault("anchor", "w")
        kw.setdefault("cursor", "hand2")
        super().__init__(master, **kw)
        self.bind("<Enter>", lambda _e: self._hot(True), add="+")
        self.bind("<Leave>", lambda _e: self._hot(False), add="+")

    def _hot(self, on: bool) -> None:
        tk.Checkbutton.configure(self, image=self._imgs[(False, on)], selectimage=self._imgs[(True, on)])


class Header(tk.Canvas):
    """제목 줄: 에셋 로고 + 제목 + 버전 (아래 막대 없음)."""

    def __init__(self, master, title: str, version: str):
        super().__init__(master, bg=BG, highlightthickness=0, bd=0)
        self.title_text, self.version_text = title, version
        self.title_font = None
        self.small_font = None
        self.min_width = 380
        self._btn = None  # 제목 줄 오른쪽(버전 왼쪽)에 놓는 작은 버튼
        self._mascot = []  # 제목 왼쪽에 놓는 애니메이션 그림 (PIL RGBA 여러 장). 없으면 예전 로고(//)
        self._mphotos = []
        self._mitem = None
        self._mi = 0
        self._manim = None
        self._mms = 260
        self._mkey = None
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Destroy>", lambda _e: self._stop_anim(), add="+")

    def set_mascot(self, frames, interval_ms: int = 260) -> None:
        """로고 자리에 같은 크기의 그림 여러 장을 돌려 가며 보여 준다 (스톱워치와 상관없이 계속)."""
        self._mascot, self._mms, self._mkey = list(frames or []), interval_ms, None
        self.redraw()
        self._stop_anim()
        if len(self._mascot) > 1:
            self._manim = self.after(self._mms, self._tick_anim)

    def _stop_anim(self) -> None:
        if self._manim is not None:
            try:
                self.after_cancel(self._manim)
            except tk.TclError:
                pass
            self._manim = None

    def _tick_anim(self) -> None:
        self._manim = None
        try:
            if self._mitem is not None and self._mphotos:
                self._mi = (self._mi + 1) % len(self._mphotos)
                self.itemconfigure(self._mitem, image=self._mphotos[self._mi])
            self._manim = self.after(self._mms, self._tick_anim)
        except tk.TclError:
            self._manim = None

    def set_button(self, btn) -> None:
        self._btn = btn
        self.redraw()

    def refresh(self, title_font, small_font, min_width: int) -> None:
        self.title_font, self.small_font, self.min_width = title_font, small_font, min_width
        if self._btn is not None:
            self._btn.set_font(small_font)
        h = int(title_font.metrics("linespace") * 1.3) + 4
        self.configure(height=h, width=min_width)
        self.redraw()

    def redraw(self) -> None:
        if self.title_font is None:
            return
        self.delete("all")
        w = max(self.winfo_width(), self.min_width)
        h = int(self["height"])
        mid = h / 2
        from PIL import ImageTk

        from . import skinpng as SP

        self._mitem = None
        if self._mascot:  # 단테 상반신 (헤더 높이는 그대로, 그림을 높이에 맞춰 줄인다)
            from PIL import Image

            bh = max(24, h - 4)
            key = (bh, len(self._mascot))
            if self._mkey != key:
                self._mkey = key
                self._mphotos = []
                for f in self._mascot:
                    bw = max(1, round(f.width * bh / f.height))
                    self._mphotos.append(ImageTk.PhotoImage(f.resize((bw, bh), Image.LANCZOS)))
            ph = self._mphotos[self._mi % len(self._mphotos)]
            self._mitem = self.create_image(6, mid, image=ph, anchor="w")
            text_x = 6 + ph.width() + 8
        else:
            mw, mh = SP.dip_size("header_mark")
            k = max(0.6, (h - 14) / mh)
            self._mark = ImageTk.PhotoImage(SP.fit("header_mark", round(mw * k), round(mh * k)))  # 에셋 로고 (축소)
            self.create_image(8, mid, image=self._mark, anchor="w")
            text_x = 8 + round(mw * k) + 10
        self.create_text(text_x, mid, text=self.title_text, anchor="w", fill=TEXT, font=self.title_font)
        self.create_text(w - 4, mid, text=self.version_text, anchor="e", fill=MUTED, font=self.small_font)
        if self._btn is not None:
            vw = self.small_font.measure(self.version_text)
            self.create_window(w - 4 - vw - 12, mid, window=self._btn, anchor="e")


def section(parent, text: str, row: int, columnspan: int = 2, pady=(12, 4)) -> None:
    """◆ 제목 + 가는 선."""
    f = ttk.Frame(parent)
    f.grid(row=row, column=0, columnspan=columnspan, sticky="ew", pady=pady)
    ttk.Label(f, text=text, style="Section.TLabel").pack(side="left")
    line = tk.Frame(f, bg=LINE, height=1)
    line.pack(side="left", fill="x", expand=True, padx=(8, 0), pady=(2, 0))


class GlassCard(tk.Canvas):
    """스모크 글라스 패널 (모서리 11px · 1px 황동 테두리 · 위쪽 반사광 · 안쪽 그림자). 내용은 .inner 에 넣는다."""

    R = 10
    PAD = 10

    def __init__(self, master, bg: Optional[str] = None, fill: str = PANEL):
        self._fill = fill
        super().__init__(master, bg=bg or _bg_of(master), highlightthickness=0, bd=0)
        self._photo = None
        self._size = (0, 0)
        self.inner = tk.Frame(self, bg=fill)
        self._win = self.create_window(self.PAD, self.PAD, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._inner_changed)
        self.bind("<Configure>", self._on_configure)

    def _inner_changed(self, _e=None) -> None:
        h = self.inner.winfo_reqheight() + 2 * self.PAD
        if getattr(self, "_want_h", None) != h:  # cget("height") 는 '7c' 같은 글자로 올 수 있어 int() 로 못 읽는다
            self._want_h = h
            self.configure(height=h)

    def _on_configure(self, e) -> None:
        self.itemconfigure(self._win, width=max(10, e.width - 2 * self.PAD))
        if (e.width, e.height) != self._size and e.width > 20 and e.height > 20:
            self._size = (e.width, e.height)
            self._paint()

    def _paint(self) -> None:
        from PIL import ImageTk

        from . import glassskin as GS

        w, h = self._size
        self._photo = ImageTk.PhotoImage(GS.panel_skin(w, h, self._fill, str(self.cget("bg")), self.R, self.PAD))
        self.delete("skin")
        self.create_image(0, 0, anchor="nw", image=self._photo, tags="skin")
        self.tag_lower("skin")


def card(parent) -> GlassCard:
    """상태 표시용 유리 카드. 내용은 card.inner 에 넣는다."""
    return GlassCard(parent)


def apply_titlebar(window) -> None:
    """Windows 11 이상에서만 제목 줄을 어두운 갈색 + 황동 글자로 칠한다 (안 되는 PC 에서는 그대로 둔다)."""
    import sys

    if sys.platform != "win32":
        return
    try:
        import ctypes

        if sys.getwindowsversion().build < 22000:  # DWMWA_CAPTION_COLOR 는 Windows 11 부터
            return
        window.update_idletasks()
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(window.winfo_id()) or window.winfo_id()

        def bgr(h: str) -> "ctypes.c_int":
            return ctypes.c_int(int(h[5:7], 16) << 16 | int(h[3:5], 16) << 8 | int(h[1:3], 16))

        dwm = ctypes.windll.dwmapi
        for attr, val in ((20, ctypes.c_int(1)), (35, bgr(BG)), (36, bgr(TEXT)), (34, bgr(EDGE))):
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:  # noqa: BLE001  제목 줄 색은 꾸밈일 뿐이라 실패해도 무시
        pass
