"""유리 질감 숫자로 시간을 그리는 위젯. 숫자 그림(assets/glass_time.png)을 배경 없이 카드 위에 그대로 올린다."""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from typing import Dict, List, Optional

from PIL import Image, ImageTk

from .stopwatch_assets import asset_path
from .theme import GOLD, PANEL

CHARS = "0123456789:."
SLOTS = 11  # H:MM:SS.mmm
COLON_ADV = 0.42  # ':' '.' 칸 너비 (숫자 칸 대비)


class GlassTime(tk.Canvas):
    def __init__(self, master, text: str = "0:00:00.000"):
        super().__init__(master, bg=PANEL, highlightthickness=0, bd=0)
        self._sheet: Optional[Image.Image] = None
        try:
            self._sheet = Image.open(asset_path("glass_time.png")).convert("RGBA")
        except (OSError, ValueError):
            self._sheet = None
        self._cells: Dict[str, ImageTk.PhotoImage] = {}
        self._items: List[int] = []
        self._advs: List[float] = []
        self._text = text
        self._font: Optional[tkfont.Font] = None
        self._txt_item: Optional[int] = None
        self.height_px = 48
        self.refresh(1.0)

    @property
    def glass(self) -> bool:
        return self._sheet is not None

    def refresh(self, scale: float) -> None:
        """글자 크기 배율이 바뀌면 숫자·배경 그림을 다시 만든다."""
        self.height_px = max(34, round(46 * scale))
        h = self.height_px
        self.delete("all")
        self._items = []
        if self._sheet is None:
            self._font = tkfont.Font(family="Consolas", size=max(10, round(17 * scale)), weight="bold")
            w = self._font.measure("0:00:00.000") + 16
            self.configure(width=w, height=h)
            self._txt_item = self.create_text(8, h // 2, text=self._text, fill=GOLD, font=self._font, anchor="w")
            return
        n = len(CHARS)
        cw = self._sheet.width // n
        k = h / self._sheet.height
        cell_w = max(1, round(cw * k))
        self._cells = {}
        for i, ch in enumerate(CHARS):
            g = self._sheet.crop((i * cw, 0, (i + 1) * cw, self._sheet.height))
            self._cells[ch] = ImageTk.PhotoImage(g.resize((cell_w, h), Image.LANCZOS))
        # 슬롯별 진행 폭: 숫자 칸은 고정, ':' '.' 칸은 좁게 (시간이 바뀌어도 글자가 흔들리지 않음)
        pattern = "0:00:00.000"
        self._advs = [cell_w * (COLON_ADV if c in ":." else 1.0) for c in pattern]
        total = round(sum(self._advs)) + 8
        self.configure(width=total, height=h)
        x = 4.0
        for adv, ch in zip(self._advs, pattern):
            self._items.append(self.create_image(round(x + adv / 2), h // 2, image=self._cells[ch]))
            x += adv
        self.set_text(self._text, force=True)

    def set_text(self, text: str, force: bool = False) -> None:
        if text == self._text and not force:
            return
        self._text = text
        if self._sheet is None:
            if self._txt_item is not None:
                self.itemconfigure(self._txt_item, text=text)
            return
        # 시:분:초.밀리초 형식이 아니거나 10시간을 넘으면 맨 앞 자리부터 잘라 11칸에 맞춘다
        t = text[-SLOTS:]
        t = t.rjust(SLOTS, "0")
        for item, ch in zip(self._items, t):
            img = self._cells.get(ch)
            if img is not None:
                self.itemconfigure(item, image=img)
