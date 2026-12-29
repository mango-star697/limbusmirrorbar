"""미니 오버레이 (PySide6/QML). 메인 앱이 이미 읽은 게임 상태를 받아 보여 주기만 한다 - 화면 인식(OCR) 스레드는 새로 만들지 않는다.
창 위치·크기·투명도·접기·항상 위·클릭 통과는 mini_qml.json 에 저장한다. 클릭 통과는 Ctrl+Alt+M 으로 풀거나 다시 켠다 (Windows)."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Property, QObject, Qt, QTimer, Signal, Slot

KW_ORDER = ("화상", "출혈", "진동", "파열", "침잠", "호흡", "충전")
KW_COLOR = {"화상": "#FF9898", "출혈": "#FFB56B", "진동": "#F5D65C", "파열": "#A6DB70", "침잠": "#AED7FF", "호흡": "#91B9FF", "충전": "#D4A6EF"}
DEFAULT_SIZE, COLLAPSED_H = (340, 230), 58
ALPHA_MIN = 0.35  # 완전히 비면 Windows 가 그 영역을 클릭 투과로 처리한다
HOTKEY_TEXT = "Ctrl+Alt+M"
DIFF_TEXT = {"hard": "HARD", "normal": "NORMAL"}


class MiniBridge(QObject):
    changed = Signal()
    clickThroughRequested = Signal(bool)

    def __init__(self, prefs_path: Optional[Path] = None):
        super().__init__()
        self.prefs_path = Path(prefs_path) if prefs_path else None
        self.send: Callable[[dict], None] = lambda m: None
        self.prefs = {"alpha": 0.9, "topmost": True, "clickthrough": False, "collapsed": False, "x": None, "y": None, "w": DEFAULT_SIZE[0], "h": DEFAULT_SIZE[1]}
        if self.prefs_path:
            try:
                self.prefs.update(json.loads(self.prefs_path.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass
        self.prefs["alpha"] = max(ALPHA_MIN, min(1.0, float(self.prefs["alpha"])))
        self.state: dict = {}
        self._stamp = time.monotonic()
        self._d: dict = {}
        self._saver = QTimer(self)
        self._saver.setSingleShot(True)
        self._saver.setInterval(500)
        self._saver.timeout.connect(self.flush)
        self._build()

    # ---- 저장 ----
    def flush(self) -> None:
        if self.prefs_path:
            try:
                self.prefs_path.write_text(json.dumps(self.prefs), encoding="utf-8")
            except OSError:
                pass

    def remember(self, **kw) -> None:
        self.prefs.update(kw)
        self._saver.start()

    # ---- 게임 상태 (메인 앱이 보내 준다) ----
    def apply_state(self, st: dict) -> None:
        self.state = dict(st or {})
        self._stamp = time.monotonic()
        self._build()
        self.changed.emit()

    def _build(self) -> None:
        s, p = self.state, self.prefs
        kw = s.get("kw") or {}
        self._d = {
            "floor": s.get("floor"), "floorText": f"{s['floor']:02d}" if isinstance(s.get("floor"), int) else "--",
            "difficulty": DIFF_TEXT.get(s.get("difficulty") or "", ""), "pack": s.get("pack") or "",
            "elapsed": float(s.get("elapsed") or 0.0), "running": bool(s.get("running")),
            "total": int(s.get("total") or 0),
            "kws": [{"name": k, "count": int(kw.get(k, 0)), "color": KW_COLOR[k]} for k in KW_ORDER],
            "alpha": p["alpha"], "topmost": bool(p["topmost"]), "clickthrough": bool(p["clickthrough"]), "collapsed": bool(p["collapsed"]),
            "hotkey": HOTKEY_TEXT, "hasState": bool(s),
        }

    @Property("QVariantMap", notify=changed)
    def d(self):  # noqa: D401
        return self._d

    # ---- QML 에서 부르는 것 ----
    @Slot(float)
    def setAlpha(self, a):
        self.remember(alpha=max(ALPHA_MIN, min(1.0, float(a))))
        self._build()
        self.changed.emit()

    @Slot(bool)
    def setTopmost(self, on):
        self.remember(topmost=bool(on))
        self._build()
        self.changed.emit()
        self.view_apply()

    @Slot(bool)
    def setClickThrough(self, on):
        self.remember(clickthrough=bool(on))
        self._build()
        self.changed.emit()
        self.view_apply()

    @Slot(bool)
    def setCollapsed(self, on):
        self.remember(collapsed=bool(on))
        self._build()
        self.changed.emit()
        self.view_apply(resize=True)

    @Slot()
    def openDex(self):
        self.send({"evt": "mini_dex"})

    @Slot()
    def goFull(self):
        self.send({"evt": "mini_full"})

    @Slot()
    def closeMini(self):
        if getattr(self, "view", None) is not None:
            self.view.close()

    def toggle_clickthrough(self) -> None:  # 전역 단축키(다른 스레드) -> 메인 스레드
        self.clickThroughRequested.emit(not self.prefs["clickthrough"])

    view = None
    view_apply = lambda self, resize=False: None  # noqa: E731  (setup_view 가 채운다)

    def flush_all(self) -> None:
        self.flush()


def setup_view(v, b: MiniBridge) -> None:
    """프레임 없는 항상 위 창 + 투명 배경(모서리 둥글게). 창 전체 opacity 는 쓰지 않고 배경 면의 알파만 쓴다."""
    from PySide6.QtGui import QColor
    b.view = v
    v.setColor(QColor(0, 0, 0, 0))
    v.setMinimumSize(__import__("PySide6.QtCore", fromlist=["QSize"]).QSize(300, COLLAPSED_H))

    def apply(resize: bool = False) -> None:
        flags = Qt.Window | Qt.FramelessWindowHint
        if b.prefs["topmost"]:
            flags |= Qt.WindowStaysOnTopHint
        if b.prefs["clickthrough"]:
            flags |= Qt.WindowTransparentForInput
        was = v.isVisible()
        if v.flags() != flags:
            v.setFlags(flags)
            if was:
                v.show()
        if resize:
            if b.prefs["collapsed"]:
                b.prefs["_h"] = v.height()
                v.setHeight(COLLAPSED_H)
            else:
                v.setHeight(int(b.prefs.get("_h") or b.prefs["h"]))

    b.view_apply = apply
    v.resize(int(b.prefs["w"]), COLLAPSED_H if b.prefs["collapsed"] else int(b.prefs["h"]))
    if b.prefs["x"] is not None and b.prefs["y"] is not None:
        from PySide6.QtGui import QGuiApplication
        x, y = int(b.prefs["x"]), int(b.prefs["y"])
        if any(s.availableGeometry().adjusted(-50, -20, 50, 50).contains(x + 40, y + 20) for s in QGuiApplication.screens()):
            v.setPosition(x, y)  # 저장된 화면이 사라졌으면 기본 위치
    apply()

    def moved(*_a):
        b.remember(x=v.x(), y=v.y())

    def resized(*_a):
        if not b.prefs["collapsed"]:
            b.remember(w=v.width(), h=v.height())
        else:
            b.remember(w=v.width())
    v.xChanged.connect(moved)
    v.yChanged.connect(moved)
    v.widthChanged.connect(resized)
    v.heightChanged.connect(resized)
    b.clickThroughRequested.connect(lambda on: b.setClickThrough(on))
    from .winhotkey import HotKey
    hk = HotKey(0x4D, b.toggle_clickthrough)  # Ctrl+Alt+M
    b.hotkey = hk
    hk.start()
    v.destroyed.connect(lambda *_: hk.stop())
