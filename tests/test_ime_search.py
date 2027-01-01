"""한글 입력기로 조합하는 글자가 도감 검색창에서 끊기지 않는지 (조합 중 '한'이 'ㅎㅏㄴ'으로 갈라지던 버그).

진짜 입력기(마이크로소프트 IME) 대신 Qt 입력기 이벤트(QInputMethodEvent)를 직접 보내 같은 경로를 시험한다.
실제 입력기로만 드러나는 부분은 사람이 한 번 확인해야 한다 (설명은 작업 보고 참고)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
pytest.importorskip("PySide6")
from PySide6.QtGui import QGuiApplication, QInputMethodEvent  # noqa: E402

from test_qml_tools import _load  # noqa: E402
from geodeonbar.giftcatalog import build  # noqa: E402
from geodeonbar.qt.giftdex_qml import DexBridge, GiftImages  # noqa: E402


def _inputs(item, out=None):
    out = [] if out is None else out
    if item.metaObject().className().startswith("QQuickTextInput"):
        out.append(item)
    for c in item.childItems():
        _inputs(c, out)
    return out


def _ime(item, preedit="", commit=""):
    ev = QInputMethodEvent(preedit, [])
    if commit:
        ev.setCommitString(commit)
    QGuiApplication.sendEvent(item, ev)
    QGuiApplication.processEvents()


def test_dex_search_keeps_hangul_composition():
    rows = build(["한계 돌파", "테스트 일반"], [("팩", "한 번 더", 2)])
    b = DexBridge(rows)
    v = _load("GiftDexMain.qml", b, ("gift", GiftImages(lambda n: None)))
    try:
        box = _inputs(v.rootObject())[0]  # 도감 화면의 입력칸은 검색창 하나뿐
        box.forceActiveFocus()
        QGuiApplication.processEvents()
        for step in ("ㅎ", "하", "한"):  # 한글 조합: ㅎ -> 하 -> 한
            _ime(box, preedit=step)
            assert box.property("preeditText") == step, step  # 조합 중인 글자가 칸에 그대로 남아 있다 (다시 써 넣어 끊기지 않는다)
            assert box.property("text") == "", step  # 아직 확정 전
            assert box.property("inputMethodComposing") is True
        assert b.query == "한" and b.model.rowCount() > 0  # 조합 중에도 '한'으로 찾는다
        _ime(box, commit="한")
        assert box.property("text") == "한" and box.property("preeditText") == ""
        assert b.query == "한" and b.model.rowCount() >= 2
        _ime(box, preedit="ㄱ")  # 이어서 다음 글자 조합
        assert box.property("text") == "한" and box.property("preeditText") == "ㄱ"
        assert b.query == "한ㄱ"
    finally:
        v.destroy()

