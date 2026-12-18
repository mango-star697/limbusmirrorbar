"""작은 화면(노트북 1366x768 등)에서 창이 화면 밖으로 잘리지 않게 하는 도우미."""
from __future__ import annotations

import sys
import tkinter as tk
from typing import Tuple

TITLE_MARGIN = 64  # 제목 줄 + 창 테두리 + 여유


def work_area(root: tk.Misc) -> Tuple[int, int]:
    """(너비, 높이): 작업 표시줄을 뺀 쓸 수 있는 화면 크기. 모르면 화면 크기에서 조금 뺀 값."""
    w, h = root.winfo_screenwidth(), root.winfo_screenheight()
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            rc = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0):  # SPI_GETWORKAREA
                return max(320, rc.right - rc.left), max(240, rc.bottom - rc.top)
        except Exception:  # noqa: BLE001
            pass
    return w, max(240, h - 48)


def clamp_size(root: tk.Misc, width: int, height: int) -> Tuple[int, int]:
    """창을 이 크기로 열 때 화면 밖으로 나가지 않는 크기."""
    aw, ah = work_area(root)
    return min(width, max(320, aw - 24)), min(height, max(240, ah - TITLE_MARGIN))


def default_scale(root: tk.Misc, current: float) -> float:
    """글자 배율을 직접 고른 적이 없을 때의 처음 배율: 작업 영역 높이가 낮으면 배율을 낮춘다 (높이 800 이하 1.0, 900 이하 1.2, 그 위는 지금 값)."""
    _aw, ah = work_area(root)
    if ah <= 800:
        return min(current, 1.0)
    if ah <= 900:
        return min(current, 1.2)
    return current
