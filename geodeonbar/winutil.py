"""Windows 전용: 오버레이 창을 클릭 투과 + (선택) 캡처 제외 + 포커스 안 뺏는 창으로 만든다."""
from __future__ import annotations

import sys

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011  # Windows 10 2004+: 이 창은 화면 캡처에서 제외


def make_click_through(tk_window, exclude_from_capture: bool = False) -> None:
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    user32.SetWindowLongW.restype = ctypes.c_long
    user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.SetWindowDisplayAffinity.restype = wintypes.BOOL

    wid = tk_window.winfo_id()
    hwnd = user32.GetParent(wid) or wid
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(
        hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
    )
    set_capture_exclusion(tk_window, exclude_from_capture)


def set_capture_exclusion(tk_window, exclude: bool) -> None:
    """True 면 녹화/스크린샷에서 이 창을 뺀다. False 면 게임과 함께 찍힌다."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
    wid = tk_window.winfo_id()
    hwnd = user32.GetParent(wid) or wid
    user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE if exclude else WDA_NONE)  # 실패해도 동작에는 지장 없음


def window_dpi(tk_window) -> int:
    """이 창이 지금 있는 모니터의 DPI (Windows 10 1607+ GetDpiForWindow). 100%=96, 125%=120, 150%=144. 알 수 없으면 0."""
    if sys.platform != "win32":
        return 0
    try:
        import ctypes

        hwnd = ctypes.windll.user32.GetParent(tk_window.winfo_id()) or tk_window.winfo_id()
        d = int(ctypes.windll.user32.GetDpiForWindow(hwnd))
        return d if 48 <= d <= 480 else 0
    except Exception:  # noqa: BLE001
        return 0


def left_button_down() -> bool:
    """마우스 왼쪽 버튼이 지금 눌려 있나 (창을 끄는 중인지 가늠). Windows 가 아니면 항상 False."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        return bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)
    except Exception:  # noqa: BLE001
        return False
