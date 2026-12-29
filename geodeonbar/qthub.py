"""메인 앱(Tk) 쪽 Qt 허브 연결. 허브 프로세스를 띄우고, 도구 열기 · 읽기 결과 전달 · 종료 정리를 맡는다.

- 허브는 앱이 연 localhost 소켓에 접속한다 (실행마다 새 인증 키, 키는 명령줄이 아니라 환경 변수로 넘긴다).
- 받은 메시지는 큐에 쌓고, Tk 쪽이 after() 로 꺼내 쓴다 (스레드에서 Tk 를 건드리지 않는다).
- 허브가 죽으면(오류 · 강제 종료) 다음 열기 때 새로 띄운다. 도구 하나가 실패해도 허브와 다른 도구는 계속 돈다.
- 그래픽 가속 초기화에 실패하면(종료 코드 75) 한 번 software 로 다시 띄운다.
"""
from __future__ import annotations

import importlib.util
import os
import queue
import secrets
import subprocess
import sys
import threading
from multiprocessing.connection import Listener
from typing import Callable, Optional

HUB_RENDER_FAIL = 75


def available() -> bool:
    """PySide6 가 있고 소스 실행(또는 Qt 를 넣은 시험 exe)일 때만 쓴다. 없으면 호출한 쪽이 Tk 창으로 돌아간다."""
    try:
        return importlib.util.find_spec("PySide6") is not None
    except (ImportError, ValueError):
        return False


class HubClient:
    def __init__(self, render: str = "auto"):
        self.render = render  # "auto" / "software"
        self.inbox: "queue.Queue[dict]" = queue.Queue()
        self.proc: Optional[subprocess.Popen] = None
        self._conn = None
        self._lock = threading.Lock()
        self._opened: dict = {}  # 열려 있다고 아는 도구 -> 마지막 open 메시지 (가속 실패 시 다시 열기용)
        self._fell_back = False
        self.last_error = ""

    # ---- 상태 ----
    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None and self._conn is not None

    def is_open(self, tool: str) -> bool:
        return self.alive() and tool in self._opened

    # ---- 시작 / 종료 ----
    def _spawn(self) -> bool:
        key = secrets.token_bytes(16)
        lst = Listener(("127.0.0.1", 0), authkey=key)
        port = lst.address[1]
        env = dict(os.environ, GEODEONBAR_HUB_KEY=key.hex())
        if self.render == "software":
            env["QT_QUICK_BACKEND"] = "software"
        cmd = [sys.executable] + ([] if getattr(sys, "frozen", False) else ["-m", "geodeonbar.qt.hub"]) + (["--qt-hub"] if getattr(sys, "frozen", False) else []) + ["--port", str(port)]
        kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}  # CREATE_NO_WINDOW
        try:
            self.proc = subprocess.Popen(cmd, env=env, **kw)
        except OSError as e:
            self.last_error = str(e)
            lst.close()
            return False
        box: dict = {}

        def acc():
            try:
                box["c"] = lst.accept()
            except Exception as e:  # noqa: BLE001
                box["e"] = e
        t = threading.Thread(target=acc, daemon=True)
        t.start()
        t.join(15)
        if "c" not in box:
            self.last_error = "허브가 연결되지 않았습니다"
            self.stop()
            try:
                lst.close()
            except OSError:
                pass
            return False
        lst.close()
        self._conn = box["c"]
        threading.Thread(target=self._read, args=(self._conn, self.proc), daemon=True).start()
        return True

    def _read(self, conn, proc) -> None:
        while True:
            try:
                msg = conn.recv()
            except (EOFError, OSError):
                break
            if msg.get("evt") == "closed":
                self._opened.pop(msg.get("tool"), None)
            elif msg.get("evt") == "opened":
                pass
            self.inbox.put(msg)
        code = proc.wait()
        if proc is self.proc:
            self._conn = None
            pending = dict(self._opened)
            self._opened.clear()
            if code == HUB_RENDER_FAIL and not self._fell_back:  # 가속 실패 -> software 로 한 번 다시
                self._fell_back = True
                self.render = "software"
                self.inbox.put({"evt": "render_fallback", "reopen": list(pending.values())})
            else:
                self.inbox.put({"evt": "hub_exit", "code": code})

    def send(self, msg: dict) -> bool:
        with self._lock:
            if not self.alive():
                return False
            try:
                self._conn.send(msg)
                return True
            except (OSError, ValueError, EOFError):
                return False

    def open(self, tool: str, **kw) -> bool:
        """도구를 연다. 이미 떠 있으면 허브가 새 창 없이 앞으로 가져온다. 허브를 못 띄우면 False (호출한 쪽이 Tk 창으로)."""
        if not self.alive() and not self._spawn():
            return False
        msg = {"cmd": "open", "tool": tool, **kw}
        if self.send(msg):
            self._opened[tool] = msg
            return True
        return False

    def stop(self) -> None:
        """앱 종료: 허브에 끝내라고 알리고, 안 끝나면 정리한다 (남는 Qt 프로세스가 없게)."""
        p, self.proc = self.proc, None
        c, self._conn = self._conn, None
        if c is not None:
            try:
                c.send({"cmd": "quit"})
            except (OSError, ValueError, EOFError):
                pass
        if p is not None:
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.terminate()
                try:
                    p.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    p.kill()
        if c is not None:
            try:
                c.close()
            except OSError:
                pass

    def drain(self, handler: Callable[[dict], None]) -> None:
        while True:
            try:
                handler(self.inbox.get_nowait())
            except queue.Empty:
                return
