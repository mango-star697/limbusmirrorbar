"""한글 입력 상태 유지 (Windows 전용).

입력칸에서 한글로 치다가 게임 같은 다른 창을 눌렀다 돌아오면 Windows 가 입력 상태를 영문으로 되돌려 놓는다.
칸에서 떠날 때 한글(IME 켜짐)이었는지 기억해 두었다가, 칸으로 돌아오면 그 상태로 다시 켠다.
영문으로 바꿔 두고 떠났으면 그대로 둔다. Windows 가 아니거나 읽지 못하면 아무것도 하지 않는다."""
from __future__ import annotations

import sys
from typing import Optional, Tuple

_saved: Optional[Tuple[int, int]] = None  # (변환 상태, 문장 상태) — 한글 켜짐으로 떠났을 때만 있다
INPUT_CLASSES = ("Entry", "TEntry", "TCombobox", "Text", "Spinbox", "TSpinbox")


def _api():
    import ctypes
    from ctypes import wintypes

    user32, imm32 = ctypes.windll.user32, ctypes.windll.imm32
    user32.GetFocus.restype = wintypes.HWND
    imm32.ImmGetContext.restype = wintypes.HANDLE
    imm32.ImmGetContext.argtypes = [wintypes.HWND]
    imm32.ImmReleaseContext.argtypes = [wintypes.HWND, wintypes.HANDLE]
    imm32.ImmGetOpenStatus.argtypes = [wintypes.HANDLE]
    imm32.ImmSetOpenStatus.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    imm32.ImmGetConversionStatus.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD)]
    imm32.ImmSetConversionStatus.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD]
    return ctypes, wintypes, user32, imm32


def remember(_e=None, api=None) -> None:
    """칸에서 떠나는 순간의 한글 입력 상태를 기억한다."""
    global _saved
    if api is None and not sys.platform.startswith("win"):
        return
    try:
        ctypes, wintypes, user32, imm32 = api or _api()
        hwnd = user32.GetFocus()
        himc = imm32.ImmGetContext(hwnd) if hwnd else None
        if not himc:
            return
        try:
            if imm32.ImmGetOpenStatus(himc):
                conv, sent = wintypes.DWORD(), wintypes.DWORD()
                imm32.ImmGetConversionStatus(himc, ctypes.byref(conv), ctypes.byref(sent))
                _saved = (int(conv.value), int(sent.value))
            else:
                _saved = None  # 영문으로 두고 떠났다
        finally:
            imm32.ImmReleaseContext(hwnd, himc)
    except Exception:  # noqa: BLE001
        pass


def restore(api=None) -> bool:
    """칸으로 돌아왔을 때 기억해 둔 한글 입력 상태로 되돌린다. 바꿨으면 True."""
    if _saved is None or (api is None and not sys.platform.startswith("win")):
        return False
    try:
        ctypes, wintypes, user32, imm32 = api or _api()
        hwnd = user32.GetFocus()
        himc = imm32.ImmGetContext(hwnd) if hwnd else None
        if not himc:
            return False
        try:
            if imm32.ImmGetOpenStatus(himc):
                return False  # 이미 한글이다
            imm32.ImmSetOpenStatus(himc, True)
            imm32.ImmSetConversionStatus(himc, _saved[0], _saved[1])
            return True
        finally:
            imm32.ImmReleaseContext(hwnd, himc)
    except Exception:  # noqa: BLE001
        return False


def install(root) -> None:
    """모든 입력칸(검색칸·콤보박스·메모)에 적용한다."""
    if not sys.platform.startswith("win"):
        return

    def on_in(_e=None) -> None:
        # 창이 다시 활성화된 직후에는 Windows 가 입력 상태를 되돌리는 중이라 잠깐 뒤에 두 번 맞춘다
        for ms in (40, 200):
            root.after(ms, restore)

    for cls in INPUT_CLASSES:
        root.bind_class(cls, "<FocusOut>", remember, add="+")
        root.bind_class(cls, "<FocusIn>", on_in, add="+")
