"""성능 진단 동의창 · 수집 항목 안내 · 전송 예정 데이터 보기 (Tkinter)."""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from typing import Callable, Optional

from . import dialogs, telemetry as T
from .theme import BG, GOLD, PANEL2, TEXT, Check, LimButton, apply_titlebar

INTRO = (
    "메모리 누수 방지, CPU 사용량 개선 및 장시간 실행 안정성 향상을 위해 성능 진단 정보를 전송할 수 있습니다.",
    "진단 정보에는 게임 화면, 계정 정보, 보유 인격 및 개인 파일이 포함되지 않습니다.",
    "수집된 개별 진단 보고서는 30일간 보관한 후 통계 데이터로 집계하고 삭제합니다. 데이터베이스는 미국 리전에 위치합니다.",
    "참여는 선택 사항이며, 동의하지 않아도 모든 기능을 정상적으로 이용할 수 있습니다. 설정에서 언제든지 참여를 중단할 수 있습니다.",
)
TITLE = "거던바 PC 성능 개선에 참여하시겠습니까?"


class TextDialog:
    """읽기 전용 글 창 (수집 항목 자세히 보기 / 전송 예정 데이터). 같은 key 는 하나만 뜨고, 다시 열면 기존 창을 앞으로 올린다."""

    def __init__(self, root, title: str, text: str, width: int = 62, height: int = 26, key: Optional[str] = None):
        self.win = dialogs.text_window(root, title, text, key or ("text:" + title), width=width, height=height)


class ConsentDialog:
    """최초 실행 또는 수집 정책이 바뀐 뒤 처음 켤 때. 체크박스는 기본 해제, 창을 그냥 닫으면 '동의하지 않음'.
    동의창은 하나만 뜬다 (다시 열면 기존 창을 앞으로). 본문이 길면 본문만 스크롤되고 체크·링크·버튼은 아래에 고정된다."""

    KEY = "consent"

    def __init__(self, root, on_done: Callable[[bool], None], width: int = 460):
        self.root, self.on_done, self._done = root, on_done, False
        if dialogs.raise_open(self.KEY):  # 이미 떠 있다: 새로 만들지 않고 앞으로만 올린다
            self.win = dialogs._open[self.KEY]
            self._done = True
            return
        p = dialogs.px(root)
        base = tkfont.nametofont("TkDefaultFont")
        title_font = tkfont.Font(family=base.cget("family"), size=base.cget("size"), weight="bold")
        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.title("성능 진단 참여")
        self.win.configure(bg=BG)
        self.win.transient(root)
        self.win.resizable(False, False)
        try:
            apply_titlebar(self.win)
        except Exception:  # noqa: BLE001
            pass
        dialogs.register(self.KEY, self.win)
        self.win.protocol("WM_DELETE_WINDOW", lambda: self._finish(False))
        self.win.bind("<Escape>", lambda _e: self._finish(False))
        lim = dialogs.limits(self.win)
        pad = round(18 * p)
        # 아래쪽(고정): 버튼 줄 -> 링크 -> 체크박스 순으로 먼저 pack
        row = tk.Frame(self.win, bg=BG)
        row.pack(side="bottom", fill="x", padx=round(14 * p), pady=(round(4 * p), round(16 * p)))
        row.columnconfigure((0, 1), weight=1, uniform="b")
        self.no = LimButton(row, "동의하지 않음", lambda: self._finish(False))   # 두 버튼은 같은 모양: 한쪽을 강조하지 않는다
        self.no.grid(row=0, column=0, sticky="ew", padx=4)
        self.yes = LimButton(row, "동의하고 계속", lambda: self._finish(True))
        self.yes.grid(row=0, column=1, sticky="ew", padx=4)
        for b in (self.no, self.yes):
            b.configure(padx=round(12 * p), pady=round(6 * p))
        link = tk.Label(self.win, text="[수집 항목 자세히 보기]", bg=BG, fg=GOLD, cursor="hand2", anchor="w")
        link.pack(side="bottom", fill="x", padx=pad, pady=(round(2 * p), round(8 * p)))
        link.bind("<Button-1>", lambda _e: TextDialog(self.win, "수집 항목 자세히 보기", T.consent_text(), key="policy"))
        self.var = tk.BooleanVar(value=False)  # 기본값: 동의 안 함
        self.chk = Check(self.win, text="성능 진단 정보 수집 및 전송에 동의합니다.", variable=self.var, command=self._sync,
                         bg=BG, fg=TEXT, activebackground=BG, activeforeground=GOLD, selectcolor=PANEL2, highlightthickness=0, bd=0, anchor="w", cursor="hand2")
        self.chk.pack(side="bottom", fill="x", padx=round(14 * p), pady=(round(12 * p), round(2 * p)))
        # 위쪽: 제목 + 스크롤되는 본문
        tk.Label(self.win, text=TITLE, bg=BG, fg=GOLD, font=title_font, anchor="w", justify="left",
                 wraplength=min(round(width * p), lim[0] - 2 * pad)).pack(side="top", fill="x", padx=pad, pady=(round(16 * p), 0))
        parts = [(para, "") for para in INTRO]
        if not T.TRANSMISSION_ENABLED:
            parts.append((T.TEST_NOTE, "muted"))
        dialogs.add_body(self.win, parts, lim, want_chars=max(20, round(width * p) // max(1, base.measure("0"))), reserve_h=round(8 * p))
        self._sync()
        dialogs.show(self.win, None)
        self.win.focus_force()
    def _sync(self) -> None:
        self.yes.configure(state="normal" if self.var.get() else "disabled")  # 체크해야만 '동의하고 계속' 이 눌린다

    def _finish(self, agreed: bool) -> None:
        if self._done:
            return
        self._done = True
        agreed = bool(agreed and self.var.get())
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.on_done(agreed)
