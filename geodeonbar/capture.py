"""게임 화면 캡처 (Windows). 림버스 창의 클라이언트 영역을 찾아 mss 로 잘라 온다.

* 게임이 '전체화면(독점)' 이면 오버레이/캡처가 안 될 수 있으니 창모드 또는 테두리 없는 창모드 권장.
* 창을 못 찾으면 주 모니터 전체를 캡처한다 (에뮬레이터 등 대비).
"""
from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass
from typing import List, Optional

from PIL import Image

MAX_WIDTH = 1920  # 인식용 프레임 최대 가로 (4K 등은 축소해서 속도 확보)


@dataclass
class Frame:
    image: Image.Image  # 분석용(축소 가능)
    left: int  # 화면 좌표계 기준 게임 영역 위치/크기 (원본 픽셀)
    top: int
    width: int
    height: int
    from_window: bool = True
    source: str = ""  # 어디서 잡았는지 (상태 표시용)
    captured_at: float = 0.0  # 화면을 잡은 시각 (time.monotonic). 처리 순서가 바뀌어도 앞뒤를 가리는 데 쓴다


def enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _norm_title(s: str) -> str:
    return "".join(s.split()).lower()


def matches_game(title: str, exe: str, titles: List[str], exes: List[str]) -> Optional[str]:
    """창 제목(정확 일치) 또는 프로세스 exe 이름으로 게임 창인지 판정. 근거 문자열을 반환."""
    if exe and exe.lower() in exes:
        return f"프로세스 {exe}"
    if title and _norm_title(title) in titles:
        return f"창 제목 {title}"
    return None


class GameGrabber:
    DEFAULT_TITLES = ["LimbusCompany", "Limbus Company"]
    DEFAULT_EXES = ["LimbusCompany.exe"]

    def __init__(
        self,
        titles: Optional[List[str]] = None,
        monitor: int = 1,
        fallback_fullscreen: bool = True,
        process_names: Optional[List[str]] = None,
    ):
        self.titles = [_norm_title(t) for t in (titles or self.DEFAULT_TITLES)]
        self.exes = [e.lower() for e in (process_names or self.DEFAULT_EXES)]
        self.monitor = monitor
        self.fallback_fullscreen = fallback_fullscreen
        self._sct = None
        self._hwnd = None  # 마지막으로 찾은 게임 창 (매번 전체 검색하지 않도록 캐시)
        self._source = ""
        self._pid_exe = {}

    # mss 는 스레드에 묶이므로 캡처 스레드 안에서 lazy 생성
    def _mss(self):
        if self._sct is None:
            import mss

            self._sct = mss.mss()
        return self._sct

    def close(self) -> None:
        if self._sct is not None:
            try:
                self._sct.close()
            except Exception:
                pass
            self._sct = None

    # ---------- Win32 ----------
    def _exe_name(self, pid: int) -> str:
        if pid in self._pid_exe:
            return self._pid_exe[pid]
        import ctypes
        import os
        from ctypes import wintypes

        k32 = ctypes.windll.kernel32
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
        ]
        k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        name = ""
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if h:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                name = os.path.basename(buf.value)
            k32.CloseHandle(h)
        self._pid_exe[pid] = name
        return name

    def _find_window(self):
        """프로세스 이름(LimbusCompany.exe) 또는 창 제목으로 게임 창을 자동 검색. 여러 개면 가장 큰 창."""
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.IsWindow.argtypes = [wintypes.HWND]
        # 캐시된 창이 아직 살아 있으면 그대로 사용
        if self._hwnd and user32.IsWindow(self._hwnd) and user32.IsWindowVisible(self._hwnd):
            return self._hwnd
        self._hwnd = None
        self._pid_exe = {pid: n for pid, n in self._pid_exe.items() if n}  # 실패 캐시는 재시도

        candidates = []  # (면적, hwnd, 근거)
        proc_t = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def cb(hwnd, _lp):
            try:
                if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):  # GW_OWNER: 소유 창(팝업) 제외
                    return True
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                exe = self._exe_name(pid.value)
                n = user32.GetWindowTextLengthW(hwnd)
                title = ""
                if n:
                    buf = ctypes.create_unicode_buffer(n + 1)
                    user32.GetWindowTextW(hwnd, buf, n + 1)
                    title = buf.value
                why = matches_game(title, exe, self.titles, self.exes)
                if why:
                    rc = wintypes.RECT()
                    user32.GetClientRect(hwnd, ctypes.byref(rc))
                    area = max(rc.right - rc.left, 0) * max(rc.bottom - rc.top, 0)
                    candidates.append((area, hwnd, why))
            except Exception:
                pass
            return True

        user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.GetWindow.restype = wintypes.HWND
        user32.EnumWindows(proc_t(cb), 0)
        if not candidates:
            return None
        candidates.sort(reverse=True)
        _, self._hwnd, self._source = candidates[0]
        return self._hwnd

    def _client_rect(self, hwnd):
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        if user32.IsIconic(hwnd):
            return None
        rc = wintypes.RECT()
        if not user32.GetClientRect(hwnd, ctypes.byref(rc)):
            return None
        pt = wintypes.POINT(0, 0)
        user32.ClientToScreen(hwnd, ctypes.byref(pt))
        w, h = rc.right - rc.left, rc.bottom - rc.top
        if w < 320 or h < 180:
            return None
        return pt.x, pt.y, w, h

    def peek(self):
        """게임 창 위치/활성 여부만 빠르게 확인 (캡처 없음, 가벼움).

        반환: None = 추적 중인 창이 없음(모니터 전체 모드 등),
              (rect|None, active) = rect 가 None 이면 최소화/종료,
              active 는 게임 창(또는 이 프로그램)이 맨 앞인지.
        """
        if sys.platform != "win32" or not self._hwnd:
            return None
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        hwnd = self._hwnd
        if not user32.IsWindow(hwnd):
            return (None, False)
        rect = self._client_rect(hwnd)
        if rect is None:
            return (None, False)
        fg = user32.GetForegroundWindow()
        active = fg == hwnd
        if not active and fg:
            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
            active = pid.value == os.getpid()  # 이 프로그램의 설정 창이 앞이어도 유지
        return (rect, bool(active))

    # ---------- public ----------
    def grab(self) -> Optional[Frame]:
        left = top = width = height = 0
        from_window = False
        source = "모니터 전체"
        if sys.platform == "win32":
            hwnd = self._find_window()
            if hwnd:
                rect = self._client_rect(hwnd)
                if rect is None:  # 최소화 등
                    return None
                left, top, width, height = rect
                from_window = True
                source = self._source
        sct = self._mss()
        if not from_window:
            if not self.fallback_fullscreen:
                return None
            mons = sct.monitors
            mon = mons[min(max(self.monitor, 1), len(mons) - 1)]
            left, top, width, height = mon["left"], mon["top"], mon["width"], mon["height"]

        shot = sct.grab({"left": left, "top": top, "width": width, "height": height})
        captured_at = time.monotonic()
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        if img.width > MAX_WIDTH:
            s = MAX_WIDTH / img.width
            img = img.resize((MAX_WIDTH, max(1, round(img.height * s))), Image.Resampling.BILINEAR)
        return Frame(img, left, top, width, height, from_window, source, captured_at)


def mask_overlay(frame: "Frame", rect) -> None:
    """캡처된 프레임에 우리 오버레이가 같이 찍혔을 때, 그 자리를 검게 덮어 인식에 영향이 없게 한다.

    rect = (x, y, w, h) 화면 좌표. 프레임이 축소돼 있으면 비율을 맞춰 계산한다.
    """
    from PIL import ImageDraw

    ox, oy, ow, oh = rect
    img = frame.image
    sx = img.width / max(1, frame.width)
    sy = img.height / max(1, frame.height)
    x0 = max(0, round((ox - frame.left) * sx))
    y0 = max(0, round((oy - frame.top) * sy))
    x1 = min(img.width, round((ox + ow - frame.left) * sx))
    y1 = min(img.height, round((oy + oh - frame.top) * sy))
    if x1 > x0 and y1 > y0:
        ImageDraw.Draw(img).rectangle((x0, y0, x1 - 1, y1 - 1), fill=(0, 0, 0))


class ImageGrabber:
    """저장된 스크린샷을 프레임처럼 돌려주는 개발/테스트용 그래버."""

    def __init__(self, path: str):
        self.image = Image.open(path).convert("RGB")

    def grab(self) -> Optional[Frame]:
        return Frame(self.image, 0, 0, self.image.width, self.image.height, from_window=False, captured_at=time.monotonic())

    def close(self) -> None:
        pass
