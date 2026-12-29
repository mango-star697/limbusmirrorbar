"""Qt 허브: 정가 계산기 · 레벨링 계산기 · 도감을 한 프로세스(한 Qt 런타임)에서 띄운다.

메인 앱(Tk)과는 localhost 연결(multiprocessing.connection, 실행마다 새 인증 키) 하나로만 이야기한다.
  앱 -> 허브   {"cmd": "open", "tool": "jeongga"|"levelup"|"dex"|"mini", ...}  이미 떠 있으면 새 창 없이 앞으로 가져온다
               {"cmd": "read_result", "what": "pass"|"box", "rd": {...}}      화면 읽기 결과 (OCR 은 앱의 기존 스레드가 한다)
               {"cmd": "mini_state", ...}                                       미니 오버레이가 보여 줄 게임 상태
               {"cmd": "quit"}
  허브 -> 앱   {"evt": "ready"} / {"evt": "read", "what"} / {"evt": "levelup_save", "state"} / {"evt": "closed", "tool"} / {"evt": "error", ...}
도구마다 QQuickView 와 QML 엔진을 따로 가진다 - 한 도구의 QML 오류가 다른 창을 멈추지 않고, 파이썬 쪽 예외는 도구 단위로 잡는다.
앱이 사라지면(연결 끊김) 허브도 스스로 끝난다. 열린 창이 하나도 없으면 잠시 뒤 끝나서 메모리를 돌려준다 (다시 열 때 앱이 새로 띄운다).
"""
from __future__ import annotations

import os
import sys
import threading
import traceback
from multiprocessing.connection import Client
from pathlib import Path
from typing import Dict, Optional

QML_DIR = Path(__file__).resolve().parent.parent / "qml"
IDLE_QUIT_MS = 30_000
EXIT_RENDER_FAIL = 75  # 그래픽 가속 초기화 실패 -> 앱이 software 로 다시 띄운다

TITLES = {"jeongga": "정가 계산기", "levelup": "인격 레벨링 계산기", "dex": "도감", "mini": "GEODEONBAR MINI"}


def main(argv: Optional[list] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    port, key = int(argv[argv.index("--port") + 1]), bytes.fromhex(os.environ.get("GEODEONBAR_HUB_KEY", ""))
    from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
    from PySide6.QtGui import QColor, QGuiApplication, QSurfaceFormat
    from PySide6.QtQuick import QQuickView

    class Inbox(QObject):
        got = Signal(object)

    fmt = QSurfaceFormat()
    fmt.setAlphaBufferSize(8)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QGuiApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    conn = Client(("127.0.0.1", port), authkey=key)
    send_lock = threading.Lock()

    def send(msg: dict) -> None:
        try:
            with send_lock:
                conn.send(msg)
        except (OSError, EOFError, ValueError):
            app.quit()

    inbox = Inbox()
    views: Dict[str, object] = {}
    bridges: Dict[str, object] = {}
    state: Dict[str, object] = {"repo": None, "mini": {}}
    idle = QTimer()
    idle.setSingleShot(True)
    idle.setInterval(IDLE_QUIT_MS)
    idle.timeout.connect(lambda: None if views else app.quit())

    def reader() -> None:  # 연결 읽기 전용 스레드 -> 메인 스레드로 신호
        while True:
            try:
                inbox.got.emit(conn.recv())
            except (EOFError, OSError):
                inbox.got.emit({"cmd": "quit"})  # 앱이 사라졌다 -> 허브도 끝낸다
                return

    class View(QQuickView):
        def __init__(self, tool):
            super().__init__()
            self.tool = tool

        def closeEvent(self, e):  # noqa: N802
            tool = self.tool
            super().closeEvent(e)
            QTimer.singleShot(0, lambda: drop(tool))

    def drop(tool: str) -> None:
        v = views.pop(tool, None)
        b = bridges.pop(tool, None)
        if b is not None:
            try:
                if hasattr(b, "flush"):
                    b.flush()
            except Exception:  # noqa: BLE001
                pass
        if v is not None:
            v.setSource(QUrl())  # QML 을 먼저 비워서 닫는 순간의 'bridge 없음' 경고를 막는다
            v.destroy()
            v.deleteLater()
        if b is not None:
            b.deleteLater()
        send({"evt": "closed", "tool": tool})
        if not views:
            idle.start()

    def build(tool: str, msg: dict):
        from . import giftdex_qml as D
        from . import jeongga_qml as J
        from . import levelup_qml as LV
        v = View(tool)
        v.engine().addImportPath(str(QML_DIR.parent))
        v.setResizeMode(QQuickView.SizeRootObjectToView)
        qml = {"jeongga": "JeonggaMain.qml", "levelup": "LevelupMain.qml", "dex": "GiftDexMain.qml", "mini": "MiniMain.qml"}[tool]
        if tool == "jeongga":
            v.engine().addImageProvider("portrait", J.Portraits())
            b = J.Bridge(Path(msg["path"]))
            b.readRequested.connect(lambda what: send({"evt": "read", "what": what}))
            size = (1120, 700)
        elif tool == "levelup":
            b = LV.LevelBridge(msg.get("state"))
            b.saveRequested.connect(lambda st: send({"evt": "levelup_save", "state": dict(st)}))
            size = (980, 640)
        elif tool == "dex":
            from ..repository import PackRepository
            if state["repo"] is None:
                repo = PackRepository(Path(msg["data_dir"]))
                if msg.get("user_icon_dir"):
                    repo.user_icon_dir = Path(msg["user_icon_dir"])
                state["repo"] = repo
            repo = state["repo"]
            v.setColor(QColor(0, 0, 0, 0))  # 창 전체 opacity 는 건드리지 않고 배경 면마다 알파를 준다
            v.engine().addImageProvider("gift", D.GiftImages(D.icon_loader(repo)))
            v.engine().addImageProvider("pack", D.PackImages(D.cover_loader(repo)))
            b = D.make_bridge_from_repo(repo)
            b.view = v
            pp = Path(msg.get("prefs", "")) if msg.get("prefs") else None
            D.attach_prefs(b, pp)
            size = (1120, 700)
        else:
            from . import mini_qml as M
            b = M.MiniBridge(Path(msg["prefs"]) if msg.get("prefs") else None)
            b.apply_state(state["mini"])
            b.send = send
            size = (340, 230)
            M.setup_view(v, b)
        v.rootContext().setContextProperty("bridge", b)
        v.sceneGraphError.connect(lambda *_a: (send({"evt": "error", "tool": tool, "why": "render"}), app.exit(EXIT_RENDER_FAIL)))
        v.setSource(QUrl.fromLocalFile(str(QML_DIR / qml)))
        if v.status() == QQuickView.Error:
            raise RuntimeError("; ".join(e.toString() for e in v.errors()))
        v.setTitle(TITLES[tool])
        if msg.get("topmost"):
            v.setFlag(Qt.WindowStaysOnTopHint, True)
        if tool != "mini":
            geo = app.primaryScreen().availableGeometry()
            v.resize(min(size[0], geo.width() - 40), min(size[1], geo.height() - 80))
        return v, b

    def handle(msg: dict) -> None:
        cmd = msg.get("cmd")
        if cmd == "quit":
            app.quit()
        elif cmd == "open":
            tool = msg.get("tool")
            idle.stop()
            v = views.get(tool)
            if v is not None:  # 이미 떠 있다 -> 새 창 없이 앞으로
                v.show()
                v.setWindowState(v.windowState() & ~Qt.WindowMinimized)
                v.raise_()
                v.requestActivate()
                return
            try:
                v, b = build(tool, msg)
            except Exception as e:  # noqa: BLE001  - 이 도구만 실패로 알린다
                send({"evt": "error", "tool": tool, "why": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-1500:]})
                if not views:
                    idle.start()
                return
            views[tool], bridges[tool] = v, b
            v.show()
            if tool == "dex" and getattr(b, "pref_acrylic", False):
                b.setAcrylic(True)
            send({"evt": "opened", "tool": tool})
        elif cmd == "read_result":
            b = bridges.get("jeongga")
            if b is not None:
                try:
                    b.apply_read(msg["what"], msg["rd"])
                except Exception as e:  # noqa: BLE001
                    send({"evt": "error", "tool": "jeongga", "why": f"{type(e).__name__}: {e}"})
        elif cmd == "mini_state":
            state["mini"] = msg.get("state", {})
            b = bridges.get("mini")
            if b is not None:
                b.apply_state(state["mini"])
        elif cmd == "close":
            v = views.get(msg.get("tool"))
            if v is not None:
                v.close()

    def safe(msg):
        try:
            handle(msg)
        except Exception as e:  # noqa: BLE001
            send({"evt": "error", "tool": msg.get("tool", ""), "why": f"{type(e).__name__}: {e}"})

    inbox.got.connect(safe)
    threading.Thread(target=reader, daemon=True).start()
    send({"evt": "ready", "pid": os.getpid()})
    code = app.exec()
    for t in list(views):
        try:
            views[t].setSource(QUrl())
            bridges[t].flush()
        except Exception:  # noqa: BLE001
            pass
    try:
        conn.close()
    except OSError:
        pass
    return code


if __name__ == "__main__":
    raise SystemExit(main())
