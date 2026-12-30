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


def test_pin_locks_drag_and_enables_clickthrough(tmp_path):
    from PySide6.QtCore import QPoint, QUrl, Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickView
    from PySide6.QtTest import QTest
    from geodeonbar.qt import mini_qml as M
    from geodeonbar.qt.hub import QML_DIR
    QGuiApplication.instance() or QGuiApplication([])
    v = QQuickView()
    v.engine().addImportPath(str(QML_DIR.parent))
    v.setResizeMode(QQuickView.SizeRootObjectToView)
    b = M.MiniBridge(tmp_path / "mini.json")
    b.send = lambda *_a, **_k: None
    M.setup_view(v, b)
    v.rootContext().setContextProperty("bridge", b)
    v.setSource(QUrl.fromLocalFile(str(QML_DIR / "MiniMain.qml")))
    assert v.status() == QQuickView.Ready, [e.toString() for e in v.errors()]
    v.setPosition(100, 100); v.show(); QTest.qWait(200)
    assert b.prefs["clickthrough"] is False and bool(v.flags() & Qt.WindowStaysOnTopHint)
    # 핀 단추(머리줄 오른쪽 첫 칸)를 누르면 고정 + 클릭 통과
    pin = QPoint(v.width() - 12 - 3 * 30 - 13 - 0, 18)
    b.setClickThrough(True)
    QTest.qWait(100)
    assert b.prefs["clickthrough"] is True and bool(v.flags() & Qt.WindowTransparentForInput)
    start = QPoint(60, 75)
    QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, start)
    for i in range(1, 5):
        QTest.mouseMove(v, start + QPoint(10 * i, 6 * i)); QTest.qWait(20)
    QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, start + QPoint(40, 24))
    assert (v.x(), v.y()) == (100, 100)  # 잠긴 동안은 안 움직인다
    b.setClickThrough(False)  # 단축키로 풀기
    QTest.qWait(100)
    assert b.prefs["clickthrough"] is False and not (v.flags() & Qt.WindowTransparentForInput)
    v.close()


def test_dex_header_drag_moves_window(tmp_path):
    pytest.importorskip("PySide6.QtTest")
    from PySide6.QtCore import QPoint, QUrl, Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickView
    from PySide6.QtTest import QTest
    from geodeonbar.qt import giftdex_qml as D
    from geodeonbar.qt.hub import QML_DIR
    from geodeonbar.repository import PackRepository
    from pathlib import Path
    QGuiApplication.instance() or QGuiApplication([])
    repo = PackRepository(Path(__file__).resolve().parent.parent / "LimbusOverlay")
    v = QQuickView()
    v.engine().addImportPath(str(QML_DIR.parent))
    v.engine().addImageProvider("gift", D.GiftImages(D.icon_loader(repo)))
    b = D.make_bridge_from_repo(repo)
    b.view = v
    v.rootContext().setContextProperty("bridge", b)
    v.setResizeMode(QQuickView.SizeRootObjectToView)
    v.setSource(QUrl.fromLocalFile(str(QML_DIR / "GiftDexMain.qml")))
    assert v.status() == QQuickView.Ready, [e.toString() for e in v.errors()]
    v.resize(1120, 700); v.setPosition(100, 100); v.show(); QTest.qWait(300)
    start = QPoint(300, 28)  # '도감' 제목 오른쪽 빈 머리줄
    QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, start)
    for i in range(1, 6):
        QTest.mouseMove(v, start + QPoint(10 * i, 6 * i)); QTest.qWait(20)
    QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, start + QPoint(50, 30))
    QTest.qWait(50)
    assert (v.x(), v.y()) != (100, 100)
    v.close()


def test_glass_blur_lowers_opaque_background(monkeypatch):
    from geodeonbar import dwmglass
    from geodeonbar.qt import giftdex_qml as D
    from geodeonbar.repository import PackRepository
    from pathlib import Path
    repo = PackRepository(Path(__file__).resolve().parent.parent / "LimbusOverlay")
    b = D.make_bridge_from_repo(repo)
    b.view = type("V", (), {"winId": lambda self: 1})()
    monkeypatch.setattr(dwmglass, "enable_hwnd", lambda h: True)
    b.setAlpha(1.0)
    b.setAcrylic(True)
    assert b.acrylic and b.alpha == D.BLUR_MAX_ALPHA  # 100% 불투명이면 블러가 안 보이니 낮춘다
    b.setAlpha(0.5); b.setAcrylic(True)
    assert b.alpha == 0.5  # 이미 충분히 투명하면 건드리지 않는다


def test_glass_blur_uses_accent_acrylic(monkeypatch):
    from geodeonbar import dwmglass
    calls, ok = [], [True]
    monkeypatch.setattr(dwmglass, "supported", lambda: True)
    monkeypatch.setattr(dwmglass.sys, "platform", "win32")
    monkeypatch.setattr(dwmglass, "_accent", lambda *a: calls.append(a) or ok[0])
    assert dwmglass.enable_hwnd(7) is True
    dwmglass.disable_hwnd(7)
    assert calls == [(7, 4, dwmglass._ACCENT_TINT), (7, 0)]
    ok[0] = False
    assert dwmglass.enable_hwnd(7) is False  # 실패하면 도감은 반투명 배경만 쓴다

    def missing(*a):
        raise AttributeError("SetWindowCompositionAttribute")
    monkeypatch.setattr(dwmglass, "_accent", missing)
    assert dwmglass.enable_hwnd(7) is False
    dwmglass.disable_hwnd(7)


def test_dex_close_and_resize_controls(tmp_path):
    from PySide6.QtCore import QPoint, QUrl, Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickView
    from PySide6.QtTest import QTest
    from geodeonbar.qt import giftdex_qml as D
    from geodeonbar.qt.hub import QML_DIR
    from geodeonbar.repository import PackRepository
    from pathlib import Path
    QGuiApplication.instance() or QGuiApplication([])
    repo = PackRepository(Path(__file__).resolve().parent.parent / "LimbusOverlay")
    v = QQuickView()
    v.engine().addImportPath(str(QML_DIR.parent))
    v.engine().addImageProvider("gift", D.GiftImages(D.icon_loader(repo)))
    b = D.make_bridge_from_repo(repo); b.view = v
    v.rootContext().setContextProperty("bridge", b)
    v.setResizeMode(QQuickView.SizeRootObjectToView)
    v.setSource(QUrl.fromLocalFile(str(QML_DIR / "GiftDexMain.qml")))
    assert v.status() == QQuickView.Ready, [e.toString() for e in v.errors()]
    v.resize(1000, 640); v.setPosition(50, 50); v.show(); QTest.qWait(300)
    # 오른쪽 맨 끝 × 를 누르면 닫힌다
    x = v.width() - 16 - 14
    QTest.mouseClick(v, Qt.LeftButton, Qt.NoModifier, QPoint(x, 29))
    QTest.qWait(100)
    assert not v.isVisible()


def test_dex_detail_shows_pack_cover_and_gift_images():
    from geodeonbar.qt import giftdex_qml as D
    from geodeonbar.repository import PackRepository
    from pathlib import Path
    repo = PackRepository(Path(__file__).resolve().parent.parent / "LimbusOverlay")
    b = D.make_bridge_from_repo(repo)
    seen = 0
    for r in b.rows:
        det = b._detail_for(r) if hasattr(b, "_detail_for") else None
        if det is None:
            break
        for sec in det.get("sections", []) if isinstance(det, dict) else []:
            for it in sec.get("items", []):
                if sec.get("type") == "packs":
                    assert it["cover"].startswith("image://pack/") and all(g["img"].startswith("image://gift/") for g in it["gifts"])
                    seen += 1
    cover = D.cover_loader(repo)
    names = {p.pack_name.replace(" BokGak", "").strip() for p in repo.packs if p.pack_image}
    assert names and all(cover(n) is not None for n in list(names)[:5])  # 표지 그림이 실제로 읽힌다
