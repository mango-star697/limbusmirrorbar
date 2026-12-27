"""한글 IME 가 '조합 중'인 글자 읽기 (Windows 전용).

Tk 입력칸은 지금 치고 있는 마지막 글자(조합 중)를 확정될 때까지 칸 안에 넣지 않는다. 그래서 '달' 하나만 쳐도
스페이스나 다음 글자를 눌러 확정해야 검색이 움직인다. 입력 중인 글자는 IME 에서 직접 읽어 올 수 있어서
(ImmGetCompositionStringW) 확정 전에도 검색어에 합쳐 쓴다. Windows 가 아니거나 읽지 못하면 빈 글자를 돌려준다."""
from __future__ import annotations

import sys

GCS_COMPSTR = 0x0008
AVAILABLE = sys.platform.startswith("win")  # 테스트에서 바꿔 끼울 수 있다


def composing() -> str:
    """지금 키보드 포커스가 있는 칸에서 조합 중인 글자 (없으면 "")."""
    if not sys.platform.startswith("win"):
        return ""
    try:
        import ctypes
        from ctypes import wintypes

        user32, imm32 = ctypes.windll.user32, ctypes.windll.imm32
        user32.GetFocus.restype = wintypes.HWND
        imm32.ImmGetContext.restype = wintypes.HANDLE
        imm32.ImmGetContext.argtypes = [wintypes.HWND]
        imm32.ImmReleaseContext.argtypes = [wintypes.HWND, wintypes.HANDLE]
        imm32.ImmGetCompositionStringW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        imm32.ImmGetCompositionStringW.restype = ctypes.c_long
        hwnd = user32.GetFocus()
        if not hwnd:
            return ""
        himc = imm32.ImmGetContext(hwnd)
        if not himc:
            return ""
        try:
            n = imm32.ImmGetCompositionStringW(himc, GCS_COMPSTR, None, 0)  # 바이트 수
            if n <= 0:
                return ""
            buf = ctypes.create_unicode_buffer(n // 2 + 1)
            imm32.ImmGetCompositionStringW(himc, GCS_COMPSTR, buf, n)
            return buf.value
        finally:
            imm32.ImmReleaseContext(hwnd, himc)
    except Exception:  # noqa: BLE001
        return ""


def merge(text: str, insert_at: int, comp: str) -> str:
    """칸 안의 글자 text 의 insert_at 위치에 조합 중인 글자를 끼워 넣은 검색어."""
    if not comp:
        return text
    i = max(0, min(len(text), insert_at))
    return text[:i] + comp + text[i:]
