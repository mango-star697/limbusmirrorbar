import pytest

from test_mini_drag import _dex_bridge


def _names(b, n):
    return [r["name"] for r in b.rows[:n]]


def test_history_is_capped_at_20_and_oldest_dropped():
    D, b = _dex_bridge()
    names = _names(b, 30)
    for n in names:
        b.gotoGift(n)
    assert len(b.history) == D.HISTORY_MAX == 20
    assert b.history[0]["query"] == names[9]  # 가장 오래된 9개는 버려졌다 (첫 이동 전 상태 + 앞 이동들)
    for _ in range(40):
        b.goBack()
    assert b.history == [] and b._d["canBack"] is False


def test_back_restores_query_filter_selection_and_scroll():
    D, b = _dex_bridge()
    kw = next(k for k in b._d["kws"] if k != D.ALL)
    b.setKeyword(kw)
    b.setQuery("")
    assert b.shown, "필터 결과가 있어야 한다"
    b.select(min(2, len(b.shown) - 1))
    picked, count, sel = b.shown[b.sel]["name"], len(b.shown), b.sel
    b.noteScroll(321.0)
    seq = b._d["scrollSeq"]
    b.gotoGift(_names(b, 1)[0])
    assert b._d["canBack"] and b._d["backLabel"] == picked
    b.noteScroll(0)
    b.goBack()
    assert (b.query, b.kw, b.sel, len(b.shown)) == ("", kw, sel, count)
    assert b.shown[b.sel]["name"] == picked
    assert b._d["scrollY"] == 321.0 and b._d["scrollSeq"] == seq + 1
    assert b._d["canBack"] is False


def test_back_from_persona_returns_to_same_gift_and_empty_back_is_noop():
    D, b = _dex_bridge()
    b.goBack()  # 기록이 없으면 아무 일도 없다
    assert b.mode == "gift" and b._d["scrollSeq"] == 0
    b.setQuery(_names(b, 1)[0])
    name = b.shown[b.sel]["name"]
    b.noteScroll(77.0)
    b.openPersona(b.pconds[0])
    assert b.mode == "persona" and b._d["canBack"]
    b.goBack()
    assert b.mode == "gift" and b.query == _names(b, 1)[0] and b.shown[b.sel]["name"] == name
    assert b._d["scrollY"] == 77.0


def test_jump_to_same_gift_does_not_add_history_and_mode_switch_clears_it():
    D, b = _dex_bridge()
    n = _names(b, 1)[0]
    b.gotoGift(n)
    h = len(b.history)
    b.gotoGift(n)  # 이미 그 기프트를 보는 중
    assert len(b.history) == h
    b.setMode("persona")
    assert b.history == []


def _view(b, D, w):
    pytest.importorskip("PySide6.QtQuick")
    pytest.importorskip("PySide6.QtTest")
    from PySide6.QtCore import QUrl
    from PySide6.QtQuick import QQuickView
    from PySide6.QtWidgets import QApplication
    from geodeonbar.qt.hub import QML_DIR
    # QGuiApplication 만 만들어 두면 같은 프로세스의 뒤 시험(QApplication 이 필요한 정가 Qt 창)이 깨진다: 위젯을 쓸 수 있는 QApplication 으로 만든다
    QApplication.instance() or QApplication([])
    v = QQuickView()
    v.engine().addImportPath(str(QML_DIR.parent))
    v.engine().addImageProvider("gift", D.GiftImages(lambda n: None))
    v.rootContext().setContextProperty("bridge", b)
    v.setResizeMode(QQuickView.SizeRootObjectToView)
    v.setSource(QUrl.fromLocalFile(str(QML_DIR / "GiftDexMain.qml")))
    assert v.status() == QQuickView.Ready, [e.toString() for e in v.errors()]
    v.resize(w, 700); v.show()
    return v


def test_narrow_window_shows_list_first_with_back_to_list_button():
    pytest.importorskip("PySide6.QtQuick")
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtTest import QTest
    D, b = _dex_bridge()
    v = _view(b, D, 700)
    QTest.qWait(200)
    root = v.rootObject()
    lst, det = root.findChild(QObject, "dexList"), root.findChild(QObject, "dexDetail")
    assert root.property("wide") is False
    assert lst.property("visible") is True and det.property("visible") is False  # 목록(검색)이 먼저
    root.setProperty("showDetail", True); QTest.qWait(50)  # 카드를 고른 뒤
    assert lst.property("visible") is False and det.property("visible") is True
    btn = root.findChild(QObject, "listBtn")
    assert btn.property("visible") is True
    QMetaObject.invokeMethod(btn, "clicked")
    QTest.qWait(50)
    assert root.property("showDetail") is False and lst.property("visible") is True
    # 인격 조건 모드도 같다: 목록만 보인다
    b.setMode("persona"); QTest.qWait(50)
    assert lst.property("visible") is True and det.property("visible") is False
    v.close()


def test_wide_window_shows_both_and_no_list_button():
    pytest.importorskip("PySide6.QtQuick")
    from PySide6.QtCore import QObject
    from PySide6.QtTest import QTest
    D, b = _dex_bridge()
    v = _view(b, D, 1120)
    QTest.qWait(200)
    root = v.rootObject()
    assert root.property("wide") is True
    assert root.findChild(QObject, "dexList").property("visible") is True
    assert root.findChild(QObject, "dexDetail").property("visible") is True
    assert root.findChild(QObject, "listBtn").property("visible") is False
    v.close()


def test_back_button_visible_after_jump_and_restores_list_scroll_in_ui():
    pytest.importorskip("PySide6.QtQuick")
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtTest import QTest
    D, b = _dex_bridge()
    v = _view(b, D, 1120)
    QTest.qWait(200)
    root = v.rootObject()
    grid = root.findChild(QObject, "dexGrid")
    assert not root.findChild(QObject, "backBtn").property("visible")
    grid.setProperty("contentY", 400.0); QTest.qWait(50)
    assert b.scroll_y == 400.0  # 목록 위치가 기록용으로 전달된다
    b.gotoGift(_names(b, 1)[0]); QTest.qWait(100)
    assert root.findChild(QObject, "backBtn").property("visible") is True
    assert grid.property("contentY") == 0
    QMetaObject.invokeMethod(root.findChild(QObject, "backBtn"), "clicked")
    QTest.qWait(300)
    assert grid.property("contentY") == 400.0
    v.close()
