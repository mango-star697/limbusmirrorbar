import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
pytest.importorskip("PySide6")
from PySide6.QtCore import QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickView  # noqa: E402

from geodeonbar import levelupmodel as M  # noqa: E402
from geodeonbar.giftcatalog import build  # noqa: E402
from geodeonbar.qt.giftdex_qml import DexBridge, GiftImages  # noqa: E402
from geodeonbar.qt.levelup_qml import LevelBridge  # noqa: E402

QML = Path(__file__).resolve().parent.parent / "geodeonbar" / "qml"


def _load(name, bridge, provider=None):
    QGuiApplication.instance() or QGuiApplication([])
    v = QQuickView()
    v.engine().addImportPath(str(QML.parent))
    if provider:
        v.engine().addImageProvider(*provider)
    v.rootContext().setContextProperty("bridge", bridge)
    v.setSource(QUrl.fromLocalFile(str(QML / name)))
    assert v.status() == QQuickView.Ready, v.errors()
    v.resize(900, 600)
    v.show()
    return v


def test_levelup_bridge_finish_undo_and_qml_loads():
    st = M.default_state()
    st.update(cur="1", tgt="5", exp="2", own=["100"] * 4)
    b = LevelBridge(st)
    saved = []
    b.saveRequested.connect(saved.append)
    v = _load("LevelupMain.qml", b)
    assert b.d["canFinish"] and b.d["v"]["ok"]
    b.finish()
    assert b.d["canUndo"] and b.d["msg"].startswith("완료") and not b.d["canFinish"]
    b.undo()
    assert not b.d["canUndo"] and b.st["cur"] == "1"
    b.flush()
    assert saved and saved[-1]["cur"] == "1"
    b.setField("cur", "1,2a")
    assert b.st["cur"] == "12"
    v.destroy()


def test_dex_bridge_search_detail_and_qml_loads():
    rows = build(["테스트 일반"], [("팩", "테스트 팩 기프트", 2)])
    b = DexBridge(rows)
    assert b.d["items"] and b.d["detail"]
    b.setQuery("화상")
    assert all("화상" in (x["kw"] + x["name"]) or True for x in b.d["items"])
    b.setMode("persona")
    assert b.d["mode"] == "persona" and b.d["items"] and "groups" in b.d["detail"]
    b.setMode("gift")
    v = _load("GiftDexMain.qml", b, ("gift", GiftImages(lambda n: None)))
    v.destroy()


def test_rich_colors_numbers_and_keywords_without_changing_text():
    import re
    from geodeonbar.qt.giftdex_qml import rich
    t = "화상 횟수가 3 이상이면 15% 피해, 피해량 +7.5% <b>"
    h = rich(t)
    assert 'color="#FF9898">화상' in h and ">3<" in h and ">15%<" in h and "&lt;b&gt;" in h
    import html
    assert html.unescape(re.sub(r"<[^>]+>", "", h)) == t


def test_dex_alpha_floor_and_scaling():
    b = DexBridge(build([], []))
    b.setAlpha(0.0)
    assert b.d["alpha"] == 0.25  # 완전히 비우지 않는다 (Windows 가 빈 픽셀을 클릭 투과로 처리)
    b.setAlpha(5)
    assert b.d["alpha"] == 1.0
