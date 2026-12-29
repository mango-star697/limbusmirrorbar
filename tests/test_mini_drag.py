"""미니 오버레이: 본체를 끌면 창이 움직인다 (머리줄 30px 에만 의존하지 않는다)."""
import pytest

pytest.importorskip("PySide6")


def test_dragging_body_moves_window(tmp_path):
    from PySide6.QtCore import QPoint, QUrl, Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickView
    from PySide6.QtTest import QTest
    from geodeonbar.qt import mini_qml as M
    from geodeonbar.qt.hub import QML_DIR
    app = QGuiApplication.instance() or QGuiApplication([])
    v = QQuickView()
    v.engine().addImportPath(str(QML_DIR.parent))
    v.setResizeMode(QQuickView.SizeRootObjectToView)
    b = M.MiniBridge(tmp_path / "mini.json")
    b.send = lambda *_a, **_k: None
    M.setup_view(v, b)
    v.rootContext().setContextProperty("bridge", b)
    v.setSource(QUrl.fromLocalFile(str(QML_DIR / "MiniMain.qml")))
    assert v.status() == QQuickView.Ready, [e.toString() for e in v.errors()]
    v.setPosition(100, 100)
    v.show()
    QTest.qWait(300)
    x0, y0 = v.x(), v.y()
    for start in (QPoint(150, 15), QPoint(60, 75)):  # 머리줄, 몸통(층 표시 칸 근처)
        v.setPosition(100, 100)
        QTest.qWait(50)
        QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, start)
        for i in range(1, 6):
            QTest.mouseMove(v, start + QPoint(10 * i, 6 * i))
            QTest.qWait(20)
        QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, start + QPoint(50, 30))
        QTest.qWait(50)
        assert (v.x(), v.y()) != (100, 100), f"창이 안 움직임: {start}"
    v.close()
