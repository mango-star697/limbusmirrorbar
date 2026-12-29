"""Windows 전역 단축키 (클릭 통과를 풀기 위한 비상 키). RegisterHotKey 를 쓰는 작은 스레드 하나. Windows 가 아니거나 등록이 안 되면 False.
게임이 포커스를 가진 상태에서도 눌리지만, 키 입력을 가로채거나 후킹하지 않는다 (등록된 조합 하나만 받는다)."""
from __future__ import annotations

import sys
import threading
from typing import Callable

MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012


class HotKey:
    def __init__(self, vk: int, callback: Callable[[], None], mods: int = MOD_CONTROL | MOD_ALT, ident: int = 0x6D69):
        self.vk, self.cb, self.mods, self.id = vk, callback, mods | MOD_NOREPEAT, ident
        self._tid = 0
        self.ok = False

    def start(self) -> bool:
        if sys.platform != "win32":
            return False
        ready = threading.Event()

        def run():
            import ctypes
            from ctypes import wintypes
            u = ctypes.windll.user32
            self._tid = ctypes.windll.kernel32.GetCurrentThreadId()
            self.ok = bool(u.RegisterHotKey(None, self.id, self.mods, self.vk))
            ready.set()
            if not self.ok:
                return
            msg = wintypes.MSG()
            while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam == self.id:
                    try:
                        self.cb()
                    except Exception:  # noqa: BLE001
                        pass
            u.UnregisterHotKey(None, self.id)

        threading.Thread(target=run, daemon=True).start()
        ready.wait(2)
        return self.ok

    def stop(self) -> None:
        if sys.platform == "win32" and self._tid:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
