"""성능 진단 동의창 · 수집 항목 안내 · 전송 예정 데이터 보기 (Tkinter)."""
from __future__ import annotations

import tkinter as tk
from typing import Callable

from . import telemetry as T
from .theme import BG, EDGE, GOLD, MUTED, PANEL2, TEXT, Check, LimButton

INTRO = (
    "메모리 누수 방지, CPU 사용량 개선 및 장시간 실행 안정성 향상을 위해 성능 진단 정보를 전송할 수 있습니다.",
    "진단 정보에는 게임 화면, 계정 정보, 보유 인격 및 개인 파일이 포함되지 않습니다.",
    "수집된 개별 진단 보고서는 30일간 보관한 후 통계 데이터로 집계하고 삭제합니다. 데이터베이스는 미국 리전에 위치합니다.",
    "참여는 선택 사항이며, 동의하지 않아도 모든 기능을 정상적으로 이용할 수 있습니다. 설정에서 언제든지 참여를 중단할 수 있습니다.",
)
TITLE = "거던바 PC 성능 개선에 참여하시겠습니까?"


class TextDialog:
    """읽기 전용 글 창 (수집 항목 자세히 보기 / 전송 예정 데이터)."""

    def __init__(self, root, title: str, text: str, width: int = 62, height: int = 26):
        self.win = tk.Toplevel(root)
        self.win.title(title)
        self.win.configure(bg=BG)
        self.win.transient(root)
        box = tk.Text(self.win, width=width, height=height, bg=PANEL2, fg=TEXT, relief="flat", wrap="word", padx=12, pady=10,
                      highlightthickness=1, highlightbackground=EDGE, insertbackground=TEXT)
        box.insert("1.0", text)
        box.configure(state="disabled")
        box.pack(fill="both", expand=True, padx=10, pady=(10, 6))
        LimButton(self.win, "닫기", self.win.destroy).pack(pady=(0, 10))


class ConsentDialog:
    """최초 실행 또는 수집 정책이 바뀐 뒤 처음 켤 때. 체크박스는 기본 해제, 창을 그냥 닫으면 '동의하지 않음'."""

    def __init__(self, root, on_done: Callable[[bool], None], width: int = 460):
        self.root, self.on_done, self._done = root, on_done, False
        self.win = tk.Toplevel(root)
        self.win.title("성능 진단 참여")
        self.win.configure(bg=BG)
        self.win.transient(root)
        self.win.resizable(False, False)
        self.win.protocol("WM_DELETE_WINDOW", lambda: self._finish(False))
        tk.Label(self.win, text=TITLE, bg=BG, fg=GOLD, font=("Malgun Gothic", 12, "bold"), anchor="w", justify="left", wraplength=width).pack(fill="x", padx=18, pady=(16, 8))
        for para in INTRO:
            tk.Label(self.win, text=para, bg=BG, fg=TEXT, anchor="w", justify="left", wraplength=width).pack(fill="x", padx=18, pady=3)
        if not T.TRANSMISSION_ENABLED:
            tk.Label(self.win, text=T.TEST_NOTE, bg=BG, fg=MUTED, anchor="w", justify="left", wraplength=width).pack(fill="x", padx=18, pady=(6, 2))
        self.var = tk.BooleanVar(value=False)  # 기본값: 동의 안 함
        self.chk = Check(self.win, text="성능 진단 정보 수집 및 전송에 동의합니다.", variable=self.var, command=self._sync,
                         bg=BG, fg=TEXT, activebackground=BG, activeforeground=GOLD, selectcolor=PANEL2, highlightthickness=0, bd=0, anchor="w", cursor="hand2")
        self.chk.pack(fill="x", padx=14, pady=(12, 2))
        link = tk.Label(self.win, text="[수집 항목 자세히 보기]", bg=BG, fg=GOLD, cursor="hand2", anchor="w")
        link.pack(fill="x", padx=18, pady=(2, 8))
        link.bind("<Button-1>", lambda _e: TextDialog(self.win, "수집 항목 자세히 보기", T.consent_text()))
        row = tk.Frame(self.win, bg=BG)
        row.pack(fill="x", padx=14, pady=(4, 16))
        row.columnconfigure((0, 1), weight=1, uniform="b")
        self.no = LimButton(row, "동의하지 않음", lambda: self._finish(False))   # 두 버튼은 같은 모양: 한쪽을 강조하지 않는다
        self.no.grid(row=0, column=0, sticky="ew", padx=4)
        self.yes = LimButton(row, "동의하고 계속", lambda: self._finish(True))
        self.yes.grid(row=0, column=1, sticky="ew", padx=4)
        self._sync()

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
