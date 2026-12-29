"""정가 계산기 QML 시험판: 브리지(상태·계산 값)와 QML 화면이 오류 없이 뜨는지."""
import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from geodeonbar import jeonggamodel as M  # noqa: E402
from geodeonbar.qt import jeongga_qml as Q  # noqa: E402


def test_bridge_values_and_save(tmp_path):
    p = tmp_path / "j.json"
    b = Q.Bridge(p)
    b.setOwned("이상", "250")
    b.setField("boxes", "10")
    d = b.d
    assert d["haveSum"] == 250 and d["needSum"] == 400 and abs(d["pct"] - 0.625) < 1e-9 and d["pctText"] == "62.5%"
    assert len(d["extra"]) == 3 and d["extra"][0] <= d["extra"][1] <= d["extra"][2]
    assert d["boxNote"] == "보유 상자 10개 차감"
    b.addTarget()
    assert len(b.d["targets"]) == 2 and b.d["targets"][0]["personas"][0] == "인격 선택"
    b.flush()
    assert M.load_state(p)["owned"]["이상"] == "250" and len(M.load_state(p)["targets"]) == 2
    b.reset()
    assert b.d["haveSum"] == 0 and len(b.d["targets"]) == 1


def test_qml_loads_without_errors(tmp_path):
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickView

    app = QGuiApplication.instance() or QGuiApplication([])
    view = QQuickView()
    view.engine().addImageProvider("portrait", Q.Portraits())
    view.engine().addImportPath(str(Q.QML_DIR.parent))
    b = Q.Bridge(tmp_path / "j.json")
    view.rootContext().setContextProperty("bridge", b)
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setSource(QUrl.fromLocalFile(str(Q.QML_DIR / "JeonggaMain.qml")))
    assert view.status() == QQuickView.Ready, [e.toString() for e in view.errors()]
    view.resize(1120, 608)
    view.show()
    for _ in range(5):
        app.processEvents()
    img = view.grabWindow()
    assert img.width() >= 1000 and not img.isNull()
    b.addTarget()
    app.processEvents()
    view.close()
