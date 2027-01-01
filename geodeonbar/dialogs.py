"""확인 · 알림 · 글 창 공용 (Tkinter).

윈도우 기본 메시지 상자는 앱의 글자 크기와 화면 배율을 따르지 않아 4K·200% 에서 본창보다 훨씬 작게 뜬다.
그래서 모든 확인·알림 창을 이 모듈로 직접 그린다.
 - 글꼴은 본창과 같은 TkDefaultFont(글자 크기 설정이 반영돼 있다), 줄바꿈 폭·여백은 (글자 배율 × 화면 배율) 로 맞춘다.
 - 버튼은 창 아래에 고정하고, 본문이 길면 본문만 스크롤한다. 창은 모니터 작업 영역(작업 표시줄 제외) 밖으로 나가지 않는다.
 - 창은 거던바 본창 가운데에 뜨되, 본창이 화면 끝에 걸쳐 있어도 작업 영역 안으로 밀어 넣는다.
 - key 가 같은 창은 하나만 뜬다 (다시 열면 기존 창을 앞으로).
"""
from __future__ import annotations

import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .theme import BG, EDGE, GOLD, MUTED, PANEL2, TEXT, LimButton, apply_titlebar

_main: Optional[tk.Misc] = None
_factor: Optional[Callable[[], float]] = None
_open: Dict[str, tk.Toplevel] = {}

FILL = 0.9  # 창이 차지할 수 있는 작업 영역 비율 (제목 줄과 여유를 남긴다)


def configure(main: tk.Misc, factor: Callable[[], float]) -> None:
    """본창과 배율 함수를 알려 준다. factor() = 글자 배율 × Windows 화면 배율 (본창이 픽셀로 잡는 칸에 곱하는 값과 같다)."""
    global _main, _factor
    _main, _factor = main, factor


def px(root: Optional[tk.Misc] = None) -> float:
    try:
        if _factor is not None:
            return max(0.5, float(_factor()))
        r = root or _main
        return max(0.75, float(r.tk.call("tk", "scaling")) * 72.0 / 96.0)
    except Exception:  # noqa: BLE001
        return 1.0


def work_area(win: tk.Misc, x: int, y: int) -> Tuple[int, int, int, int]:
    """(x, y) 가 있는 모니터의 작업 영역 (왼쪽, 위, 오른쪽, 아래). 못 구하면 화면 전체."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class _MI(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

            u = ctypes.windll.user32
            u.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
            u.MonitorFromPoint.restype = ctypes.c_void_p
            u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MI)]
            hm = u.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2)  # MONITOR_DEFAULTTONEAREST
            mi = _MI()
            mi.cbSize = ctypes.sizeof(_MI)
            if hm and u.GetMonitorInfoW(hm, ctypes.byref(mi)):
                r = mi.rcWork
                if r.right > r.left and r.bottom > r.top:
                    return r.left, r.top, r.right, r.bottom
        except Exception:  # noqa: BLE001
            pass
    return 0, 0, int(win.winfo_screenwidth()), int(win.winfo_screenheight())


def _anchor_center(win: tk.Misc, anchor: Optional[tk.Misc]) -> Tuple[int, int]:
    a = anchor or _main
    try:
        if a is not None and a.winfo_exists() and a.state() not in ("withdrawn", "iconic") and a.winfo_width() > 1:
            return a.winfo_rootx() + a.winfo_width() // 2, a.winfo_rooty() + a.winfo_height() // 2
    except tk.TclError:
        pass
    return int(win.winfo_screenwidth()) // 2, int(win.winfo_screenheight()) // 2


def limits(win: tk.Misc, anchor: Optional[tk.Misc] = None) -> Tuple[int, int]:
    """창이 가질 수 있는 최대 (너비, 높이) = 본창이 있는 모니터 작업 영역의 90%."""
    cx, cy = _anchor_center(win, anchor)
    l, t, r, b = work_area(win, cx, cy)
    return int((r - l) * FILL), int((b - t) * FILL)


def place(win: tk.Toplevel, anchor: Optional[tk.Misc] = None) -> None:
    """본창 가운데에 놓되, 작업 영역 밖으로 나가지 않게 밀어 넣는다 (창이 작업 영역보다 크면 줄인다)."""
    win.update_idletasks()
    cx, cy = _anchor_center(win, anchor)
    l, t, r, b = work_area(win, cx, cy)
    w, h = min(win.winfo_reqwidth(), r - l), min(win.winfo_reqheight(), b - t)
    x = max(l, min(cx - w // 2, r - w))
    y = max(t, min(cy - h // 2, b - h))
    win.geometry(f"{w}x{h}+{x}+{y}")


def new_window(parent: tk.Misc, title: str) -> tk.Toplevel:
    win = tk.Toplevel(parent)
    win.withdraw()  # 크기를 다 잡은 뒤에 보여 준다 (깜박임·위치 튐 방지)
    win.title(title)
    win.configure(bg=BG)
    win.transient(parent)
    win.resizable(False, False)
    try:
        apply_titlebar(win)
    except Exception:  # noqa: BLE001
        pass
    return win


def show(win: tk.Toplevel, anchor: Optional[tk.Misc]) -> None:
    place(win, anchor)
    win.deiconify()
    win.lift()


def count_lines(font: tkfont.Font, text: str, width: float) -> int:
    """글을 width(px) 폭에 단어 단위로 줄바꿈했을 때의 줄 수 (Text 의 wrap=word 와 같은 방식, 긴 낱말은 글자 단위로 꺾는다)."""
    space = font.measure(" ")
    total = 0
    for para in text.split("\n"):
        lines, cur = 1, 0.0
        for word in para.split(" "):
            w = font.measure(word)
            add = w if cur == 0 else space + w
            if cur + add <= width:
                cur += add
                continue
            if cur:
                lines += 1
            if w > width:
                lines += int(w // width)
                cur = w % width
            else:
                cur = w
        total += lines
    return total


def add_body(win: tk.Toplevel, parts: Sequence[Tuple[str, str]], lim: Tuple[int, int], *, want_chars: Optional[int] = None,
             want_lines: Optional[int] = None, boxed: bool = False, font: Optional[tkfont.Font] = None,
             reserve_h: int = 0) -> tk.Text:
    """본문(스크롤되는 읽기 전용 글). parts = [(글, 태그)] — 태그 "muted" 는 흐린 글자. 호출 전에 아래쪽 버튼 줄을 먼저 pack 해 둔다.
    너비는 글이 자연스럽게 놓이는 폭 (한 줄이 너무 길면 줄바꿈), 높이는 작업 영역을 넘지 않는 만큼이고 넘치면 스크롤바가 생긴다."""
    p = px(win)
    pad = round(18 * p)
    font = font or tkfont.nametofont("TkDefaultFont")
    zero = max(1, font.measure("0"))
    sb_w = round(14 * p)
    text = "\n\n".join(t for t, _ in parts)
    if want_chars:
        wrap = want_chars * zero
    else:
        longest = max((font.measure(line) for line in text.split("\n")), default=0)
        wrap = max(round(300 * p), min(longest + zero, round(520 * p)))
    wrap = max(zero * 12, min(wrap, lim[0] - 2 * pad - sb_w))
    frame = tk.Frame(win, bg=BG)
    frame.pack(side="top", fill="both", expand=True, padx=pad, pady=(pad, max(2, pad // 2)))
    box = tk.Text(frame, width=max(12, wrap // zero), height=1, wrap="word", bg=PANEL2 if boxed else BG, fg=TEXT, font=font,
                  relief="flat", bd=0, highlightthickness=1 if boxed else 0, highlightbackground=EDGE, insertbackground=TEXT,
                  padx=round(10 * p) if boxed else 0, pady=round(8 * p) if boxed else 0, cursor="arrow", takefocus=0,
                  spacing1=0, spacing3=0)
    box.tag_configure("muted", foreground=MUTED)
    for i, (t, tag) in enumerate(parts):
        box.insert("end", ("\n\n" if i else "") + t, tag or ())
    box.configure(state="disabled")
    sb = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
    box.configure(yscrollcommand=sb.set)
    box.pack(side="left", fill="both", expand=True)
    win.update_idletasks()
    lines = count_lines(font, text, int(box.cget("width")) * zero * 0.98)  # 보이기 전에는 Text 가 줄 수를 못 세므로 직접 센다
    line_h = max(1, font.metrics("linespace"))
    other = win.winfo_reqheight() - box.winfo_reqheight() + reserve_h  # 본문 밖의 높이 (제목 줄·버튼 줄·여백)
    allowed = max(line_h * 3, lim[1] - other)
    vis = max(1, min(min(lines, want_lines) if want_lines else lines, max(3, allowed // line_h)))
    box.configure(height=vis)
    if lines > vis:  # 넘치면 스크롤바 (본문만 스크롤되고 버튼은 그대로)
        sb.pack(side="right", fill="y", padx=(round(6 * p), 0))
    # 마우스 휠: Windows 는 휠을 초점 위젯(주로 버튼)에 보내므로 본문 위가 아니어도 이 창 안이면 본문을 스크롤한다
    win._lmb_wheel_box = box  # type: ignore[attr-defined]
    box.bind("<MouseWheel>", lambda e: _wheel_scroll(win, e))
    if not getattr(win, "_lmb_wheel_bound", False):
        win._lmb_wheel_bound = True  # type: ignore[attr-defined]
        win.bind("<MouseWheel>", lambda e: _wheel_scroll(win, e), add="+")
    return box


def _wheel_scroll(win: tk.Toplevel, e) -> str:
    box = getattr(win, "_lmb_wheel_box", None)
    try:
        if box is not None and box.yview() != (0.0, 1.0):
            box.yview_scroll(-1 if e.delta > 0 else 1, "units")
    except tk.TclError:
        pass
    return "break"  # Text 기본 휠 동작과 겹쳐서 두 번 굴러가지 않게


def buttons(win: tk.Toplevel, specs: Sequence[Tuple[str, Callable[[], None], bool]]) -> List[LimButton]:
    """아래쪽에 고정되는 버튼 줄. specs = [(글, 동작, 강조)]. 본문보다 먼저 pack 해서 항상 보이게 한다."""
    p = px(win)
    row = tk.Frame(win, bg=BG)
    row.pack(side="bottom", pady=(0, round(14 * p)), padx=round(14 * p))
    out = []
    for text, cmd, accent in specs:
        b = LimButton(row, text, cmd, accent=accent)
        b.configure(padx=round(14 * p), pady=round(6 * p))
        b.pack(side="left", padx=round(6 * p))
        out.append(b)
    return out


def _modal(win: tk.Toplevel, anchor: Optional[tk.Misc], focus: Optional[tk.Misc] = None) -> None:
    show(win, anchor)
    try:
        win.grab_set()
    except tk.TclError:
        pass
    win.focus_force()
    if focus is not None:
        focus.focus_set()
    win.wait_window()


def ask(parent: tk.Misc, title: str, text: str, ok_text: str = "예", cancel_text: str = "아니요", default_ok: bool = False,
        ok_accent: bool = False, key: Optional[str] = None, anchor: Optional[tk.Misc] = None) -> bool:
    """[cancel_text] [ok_text] 두 버튼 확인창. Esc·창 닫기는 취소, Enter 는 default_ok 에 따른다.
    기본 선택 쪽 버튼이 금색 강조다 (ok_accent 가 True 면 실행 버튼을 강조). key 가 같은 창이 이미 있으면 그 창을 앞으로 올리고 False."""
    if key and raise_open(key):
        return False
    win = new_window(parent, title)
    if key:
        register(key, win)
    ans = {"ok": False}

    def done(v: bool) -> None:
        ans["ok"] = v
        win.destroy()

    lim = limits(win, anchor)
    b_cancel, b_ok = buttons(win, [(cancel_text, lambda: done(False), not (ok_accent or default_ok)), (ok_text, lambda: done(True), ok_accent)])
    add_body(win, [(text, "")], lim)
    win.protocol("WM_DELETE_WINDOW", lambda: done(False))
    win.bind("<Escape>", lambda _e: done(False))
    win.bind("<Return>", lambda _e: done(default_ok))
    _modal(win, anchor, b_ok if default_ok else b_cancel)
    return ans["ok"]


def notice(parent: tk.Misc, title: str, text: str, ok_text: str = "확인", key: Optional[str] = None, anchor: Optional[tk.Misc] = None) -> None:
    """[확인] 하나뿐인 알림창 (오류·안내 모두)."""
    if key and raise_open(key):
        return
    win = new_window(parent, title)
    if key:
        register(key, win)
    lim = limits(win, anchor)
    (b,) = buttons(win, [(ok_text, win.destroy, True)])
    add_body(win, [(text, "")], lim)
    win.protocol("WM_DELETE_WINDOW", win.destroy)
    win.bind("<Escape>", lambda _e: win.destroy())
    win.bind("<Return>", lambda _e: win.destroy())
    _modal(win, anchor, b)


# ---------- 같은 창은 하나만 ----------
def register(key: str, win: tk.Toplevel) -> None:
    _open[key] = win

    def gone(e) -> None:
        if str(e.widget) == str(win) and _open.get(key) is win:
            _open.pop(key, None)

    win.bind("<Destroy>", gone, add="+")


def bring_front(win: tk.Misc) -> None:
    """창을 앞으로: 최소화돼 있으면 복원하고, 가려져 있으면 올리고, 입력 초점을 준다."""
    try:
        if str(win.state()) in ("iconic", "withdrawn"):
            win.deiconify()
        win.lift()
        win.focus_force()
    except tk.TclError:
        pass


def raise_open(key: str) -> bool:
    """key 창이 이미 떠 있으면 앞으로 올리고 True."""
    w = _open.get(key)
    if w is None:
        return False
    try:
        if not w.winfo_exists():
            _open.pop(key, None)
            return False
    except tk.TclError:
        _open.pop(key, None)
        return False
    bring_front(w)
    return True

def is_open(key: str) -> bool:
    w = _open.get(key)
    try:
        return bool(w is not None and w.winfo_exists())
    except tk.TclError:
        return False


def _fill_text(win: tk.Toplevel, text: str, width: int, height: int, anchor: Optional[tk.Misc]) -> None:
    """글 창의 본문을 (다시) 채운다. 크기는 새 글에 맞추고, 창 위치는 유지한다 (작업 영역 밖으로만 안 나가게 보정)."""
    old = getattr(win, "_lmb_body", None)
    if old is not None:
        old.destroy()
    box = add_body(win, [(text, "")], limits(win, anchor), want_chars=width, want_lines=height, boxed=True)
    win._lmb_body = box.master  # type: ignore[attr-defined]
    win._lmb_args = (text, width, height, anchor)  # type: ignore[attr-defined]
    win.update_idletasks()
    if old is None:
        return
    x, y = win.winfo_x(), win.winfo_y()
    l, t, r, b = work_area(win, x + win.winfo_width() // 2, y + win.winfo_height() // 2)
    w, h = min(win.winfo_reqwidth(), r - l), min(win.winfo_reqheight(), b - t)
    win.geometry(f"{w}x{h}+{max(l, min(x, r - w))}+{max(t, min(y, b - h))}")


def relayout_all() -> None:
    """앱을 켠 채 글자 크기·화면 배율이 바뀌면, 떠 있는 글 창을 새 배율에 맞춰 다시 짠다 (새로 여는 창은 열 때 현재 배율을 쓴다)."""
    for w in list(_open.values()):
        args = getattr(w, "_lmb_args", None)
        try:
            if args is not None and w.winfo_exists():
                _fill_text(w, *args)
        except tk.TclError:
            pass


def text_window(parent: tk.Misc, title: str, text: str, key: str, width: int = 62, height: int = 26,
                anchor: Optional[tk.Misc] = None) -> tk.Toplevel:
    """읽기 전용 글 창 (모달 아님). key 마다 창은 하나: 다시 열면 새 창 없이 제목과 내용만 바꾸고,
    최소화돼 있으면 복원해서 앞으로 올린다. 창을 닫은 뒤에는 다시 열린다. 길면 본문만 스크롤된다."""
    if is_open(key):
        win = _open[key]
        win.title(title)
        _fill_text(win, text, width, height, anchor)
        bring_front(win)
        return win
    win = new_window(parent, title)
    win.transient("")  # 모달이 아니니 독립 창: 자체로 최소화·복원할 수 있다 (transient 창은 따로 최소화가 안 된다)
    win.resizable(True, True)
    register(key, win)
    buttons(win, [("닫기", win.destroy, False)])
    _fill_text(win, text, width, height, anchor)
    win.bind("<Escape>", lambda _e: win.destroy())
    show(win, anchor)
    win.focus_force()
    return win