import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
pytest.importorskip("PySide6")
from PySide6.QtCore import QObject, QPoint, QUrl, Qt  # noqa: E402
from PySide6.QtQml import QJSEngine  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

QML = Path(__file__).resolve().parent.parent / "geodeonbar" / "qml"


def _js():
    QGuiApplication.instance() or QGuiApplication([])
    eng = QJSEngine()
    src = (QML / "search.js").read_text(encoding="utf-8").replace(".pragma library", "")
    eng.evaluate(src)
    return eng


def _call(eng, fn, *args):
    import json
    return eng.evaluate(f"JSON.stringify({fn}({','.join(json.dumps(a, ensure_ascii=False) for a in args)}))").toString()


NAMES = ["인격 선택", "N사 클러그 이상", "LCB 수감자 이상", "7협회 파이프 이상", "W사 B급 이상", "남부 세븐 협회 이상", "해진 우산"]


def test_substring_space_and_case():
    e = _js()
    assert _call(e, "matches", "남부 세븐 협회 이상", "세븐협회") == "true"
    assert _call(e, "matches", "LCB 수감자", "lcb") == "true"
    assert _call(e, "matches", "해진 우산", "우 산") == "true"
    assert _call(e, "matches", "해진 우산", "깨진") == "false"


def test_choseong():
    e = _js()
    assert _call(e, "matches", "해진 우산", "ㅎㅈㅇㅅ") == "true"
    assert _call(e, "matches", "해진 우산", "ㅈㅇ") == "true"
    assert _call(e, "matches", "해진 우산", "ㅎㅎ") == "false"
    assert _call(e, "matches", "해진 우산", "ㅎ진") == "true"  # 섞어 쓰기


def test_filter_order_and_empty_query():
    import json
    e = _js()
    r = json.loads(_call(e, "filter", NAMES, "이상"))
    assert [x["index"] for x in r] == [1, 2, 3, 4, 5]
    assert len(json.loads(_call(e, "filter", NAMES, ""))) == len(NAMES)
    assert json.loads(_call(e, "filter", NAMES, "ㅋㅋㅋㅋ")) == []


def _type(view, ch):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QKeyEvent
    for t in (QEvent.KeyPress, QEvent.KeyRelease):
        QGuiApplication.sendEvent(view, QKeyEvent(t, 0, Qt.NoModifier, ch))


def test_search_combo_keyboard_and_filters():
    from PySide6.QtQuick import QQuickView
    from PySide6.QtTest import QTest
    app = QGuiApplication.instance() or QGuiApplication([])
    view = QQuickView()
    view.engine().addImportPath(str(QML.parent))
    src = 'import QtQuick\nimport "."\nItem { width: 300; height: 400; property int got: -1\n SearchCombo { objectName: "c"; width: 200; model: ["인격 선택", "해진 우산", "깨진 안경", "부치지 못한 편지"]; onActivated: (i) => parent.got = i } }'
    p = QML / "_t.qml"
    p.write_text(src, encoding='utf-8')
    try:
        view.setSource(QUrl.fromLocalFile(str(p)))
        assert view.status() == QQuickView.Ready, view.errors()
        view.show()
        QTest.qWait(100)
        c = view.rootObject().findChild(QObject, "c")
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(50, 15))
        QTest.qWait(200)
        for ch in "ㅂㅊ":
            _type(view, ch)
        QTest.qWait(100)
        assert [r["index"] for r in c.property("results").toVariant()] == [3]
        QTest.keyClick(view, Qt.Key_Return)
        QTest.qWait(100)
        assert view.rootObject().property("got") == 3
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(50, 15))
        QTest.qWait(200)
        for ch in "ㅋㅋㅋ":
            _type(view, ch)
        QTest.qWait(100)
        assert c.property("results").toVariant() == []
        QTest.keyClick(view, Qt.Key_Escape)
        QTest.qWait(100)
        assert view.rootObject().property("got") == 3
    finally:
        p.unlink(missing_ok=True)
        view.destroy()
