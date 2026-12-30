"""Windows 11 유리 효과 켜고 끄기. enable/disable 은 합성 기프트(Tk) 창의 '유리 효과'(시스템 백드롭),
enable_hwnd/disable_hwnd 는 Qt 도감의 '유리 블러'(accent 아크릴)가 쓴다.

글자는 창 알파가 아니라 평소처럼 그려지므로 불투명 그대로다. 지원하지 않는 PC(Windows 10, 빌드 22621 미만)나 호출이 실패하면
False 를 돌려주고 아무것도 바꾸지 않는다. 클릭 투과 · 화면 인식 · 설정과는 관계없다.
"""
from __future__ import annotations

import sys

_DARK, _CAPTION, _TEXT, _BACKDROP = 20, 35, 36, 38
_COLOR_DEFAULT = 0xFFFFFFFF
_BACKDROP_NONE, _BACKDROP_ACRYLIC = 1, 3
# Qt 창(enable_hwnd) 전용
_WCA_ACCENT_POLICY = 19
_ACCENT_NONE, _ACCENT_ACRYLIC = 0, 4
_ACCENT_TINT = 0x66101315  # AABBGGRR: 흑갈색 #151310 을 40% 로 덮는다


def supported() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return sys.getwindowsversion().build >= 22621  # DWMWA_SYSTEMBACKDROP_TYPE 는 22H2 부터
    except Exception:  # noqa: BLE001
        return False


def _handles(window):
    import ctypes

    window.update_idletasks()
    user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
    hwnd = user32.GetParent(window.winfo_id()) or window.winfo_id()
    return ctypes, dwm, hwnd


def _set(ctypes, dwm, hwnd, attr: int, value: int, unsigned: bool = False) -> int:
    v = ctypes.c_uint(value) if unsigned else ctypes.c_int(value)
    return dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))


def _frame(ctypes, dwm, hwnd, size: int) -> int:
    class MARGINS(ctypes.Structure):
        _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]

    return dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(size, size, size, size)))


def enable(window) -> bool:
    """아크릴을 켠다. 하나라도 실패하면 되돌리고 False."""
    if not supported():
        return False
    try:
        c, dwm, hwnd = _handles(window)
        rcs = [_set(c, dwm, hwnd, _DARK, 1), _frame(c, dwm, hwnd, -1), _set(c, dwm, hwnd, _BACKDROP, _BACKDROP_ACRYLIC),
               _set(c, dwm, hwnd, _CAPTION, _COLOR_DEFAULT, True), _set(c, dwm, hwnd, _TEXT, 0xFFFFFF, True)]
        if any(rc != 0 for rc in rcs):
            disable(window)
            return False
        return True
    except Exception:  # noqa: BLE001
        return False


def set_margins(window, left: int, right: int, top: int, bottom: int) -> bool:
    """유리가 비치는 영역을 창 가장자리 띠(왼쪽·오른쪽·위·아래 두께)로 줄인다. 띠 안쪽 본문은 보통 창처럼 불투명하게 그려져서,
    진한 차콜 패널이 밝은 배경 위에서도 비치지 않는다. 실패하면 False (그때는 -1 = 창 전체 유리 그대로)."""
    if not supported():
        return False
    try:
        import ctypes

        c, dwm, hwnd = _handles(window)

        class MARGINS(ctypes.Structure):
            _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]

        m = MARGINS(max(1, int(left)), max(1, int(right)), max(1, int(top)), max(1, int(bottom)))
        return dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(m)) == 0
    except Exception:  # noqa: BLE001
        return False


def disable(window) -> None:
    """원래 상태로. (제목줄 색은 부른 쪽에서 apply_titlebar 로 다시 칠한다)"""
    if not supported():
        return
    try:
        c, dwm, hwnd = _handles(window)
        _set(c, dwm, hwnd, _BACKDROP, _BACKDROP_NONE)
        _frame(c, dwm, hwnd, 0)
    except Exception:  # noqa: BLE001
        pass


def _accent(hwnd: int, state: int, color: int = 0) -> bool:
    """SetWindowCompositionAttribute(WCA_ACCENT_POLICY). 문서화되지 않은 user32 함수라 없거나 바뀌면 예외 또는 False."""
    import ctypes
    from ctypes import wintypes

    class ACCENT(ctypes.Structure):
        _fields_ = [("state", ctypes.c_int), ("flags", ctypes.c_int), ("color", ctypes.c_uint), ("anim", ctypes.c_int)]

    class DATA(ctypes.Structure):
        _fields_ = [("attr", ctypes.c_int), ("data", ctypes.c_void_p), ("size", ctypes.c_size_t)]

    accent = ACCENT(state, 2, color, 0)
    data = DATA(_WCA_ACCENT_POLICY, ctypes.cast(ctypes.byref(accent), ctypes.c_void_p), ctypes.sizeof(accent))
    call = ctypes.WinDLL("user32").SetWindowCompositionAttribute
    call.argtypes, call.restype = [wintypes.HWND, ctypes.POINTER(DATA)], wintypes.BOOL
    return bool(call(hwnd, ctypes.byref(data)))


def enable_hwnd(hwnd: int) -> bool:
    """Qt 창처럼 Tk 가 아닌 창(hwnd)에 뒤 창이 흐리게 비치는 아크릴을 켠다. 실패하면 False (그러면 호출한 쪽이 반투명 차콜 배경만 쓴다).
    시스템 백드롭(DWMWA_SYSTEMBACKDROP_TYPE)은 투명 Qt 창에서 뒤 창 대신 회색 재질만 보여서 쓰지 않는다."""
    if not supported() or not hwnd:
        return False
    try:
        return _accent(hwnd, _ACCENT_ACRYLIC, _ACCENT_TINT)
    except Exception:  # noqa: BLE001
        return False


def disable_hwnd(hwnd: int) -> None:
    if sys.platform != "win32" or not hwnd:
        return
    try:
        _accent(hwnd, _ACCENT_NONE)
    except Exception:  # noqa: BLE001
        pass
