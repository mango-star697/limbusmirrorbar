"""인격 레벨링 계산기 (PySide6 + QML). 계산은 levelupmodel / levelup 그대로, 화면만 QML.
저장은 직접 하지 않고 변경 신호(saveRequested)로 알린다 - 설정 파일은 본 프로그램(Tk)만 쓴다 (hub 가 이어 준다)."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from .. import levelup as L
from .. import levelupmodel as M

QML_DIR = Path(__file__).resolve().parent.parent / "qml"


class LevelBridge(QObject):
    changed = Signal()
    saveRequested = Signal("QVariantMap")

    def __init__(self, state: dict | None = None):
        super().__init__()
        self.st = M.sanitize(state)
        self._d: dict = {}
        self._msg = ""
        self._saver = QTimer(self)
        self._saver.setSingleShot(True)
        self._saver.setInterval(300)
        self._saver.timeout.connect(self.flush)
        self._build()

    def flush(self) -> None:
        self.saveRequested.emit(dict(self.st))

    def _build(self) -> None:
        v = M.compute(self.st)
        self._d = {
            "cur": self.st["cur"], "tgt": self.st["tgt"], "exp": self.st["exp"], "own": list(self.st["own"]), "mode": self.st["mode"],
            "tickets": [n for n, _ in L.TICKETS], "modes": [{"label": s, "value": k} for (k, _), s in zip(L.MODES, ("경험치 낭비 최소화", "사용 티켓 수 최소화", "고등급 티켓 보존"))],
            "canUndo": bool(self.st.get("undo")), "msg": self._msg, "v": v,
            "canFinish": v["left"] is not None and not v["error"], "tierExp": [e for _, e in L.TICKETS],
        }

    def _touch(self, msg: str = "") -> None:
        self._msg = msg
        self._build()
        self.changed.emit()
        self._saver.start()

    @Property("QVariantMap", notify=changed)
    def d(self):  # noqa: D401
        return self._d

    @Slot(str, str)
    def setField(self, key, text):
        self.st[key] = "".join(ch for ch in text if ch.isdigit() or ch == ",").replace(",", "") if key != "mode" else text
        self._touch()

    @Slot(int, str)
    def setOwn(self, i, text):
        self.st["own"][i] = "".join(ch for ch in text if ch.isdigit())
        self._touch()

    @Slot(str)
    def setMode(self, mode):
        self.st["mode"] = mode
        self._touch()

    @Slot()
    def finish(self):
        msg = M.finish(self.st)
        if msg:
            self._touch(msg)

    @Slot()
    def undo(self):
        if M.undo(self.st):
            self._touch("실행 취소했습니다. 이전 입력으로 돌렸습니다.")

    @Slot()
    def reset(self):
        self.st = M.default_state()
        self._touch()

    def set_state(self, st: dict) -> None:
        self.st = M.sanitize(st)
        self._touch()


def main(argv=None) -> int:
    import json
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickView
    argv = list(sys.argv[1:] if argv is None else argv)
    state = None
    if argv and not argv[0].startswith("--"):
        try:
            state = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = None
    app = QGuiApplication(sys.argv[:1])
    view = QQuickView()
    view.engine().addImportPath(str(QML_DIR.parent))
    br = LevelBridge(state)
    view.rootContext().setContextProperty("bridge", br)
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setSource(QUrl.fromLocalFile(str(QML_DIR / "LevelupMain.qml")))
    if view.status() == QQuickView.Error:
        for e in view.errors():
            print(e.toString(), file=sys.stderr)
        return 2
    view.setTitle("인격 레벨링 계산기")
    w, h = 980, 640
    if "--size" in argv:
        w, h = (int(x) for x in argv[argv.index("--size") + 1].split("x"))
    view.resize(w, h)
    view.show()
    if "--shot" in argv:
        out = argv[argv.index("--shot") + 1]
        QTimer.singleShot(900, lambda: (view.grabWindow().save(out), app.quit()))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
