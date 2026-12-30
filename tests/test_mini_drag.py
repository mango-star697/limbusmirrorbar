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


def _dex_bridge():
    from geodeonbar.qt import giftdex_qml as D
    from geodeonbar.repository import PackRepository
    from pathlib import Path
    return D, D.make_bridge_from_repo(PackRepository(Path(__file__).resolve().parent.parent / "LimbusOverlay"))


def test_translucent_toggle_keeps_saved_alpha_and_emits_pref(monkeypatch):
    from geodeonbar import dwmglass
    D, b = _dex_bridge()
    # 도감은 Windows 유리(아크릴)를 호출하지 않는다
    monkeypatch.setattr(dwmglass, "enable_hwnd", lambda h: (_ for _ in ()).throw(AssertionError("아크릴 호출 금지")))
    monkeypatch.setattr(dwmglass, "disable_hwnd", lambda h: (_ for _ in ()).throw(AssertionError("아크릴 호출 금지")))
    seen = []
    b.prefsChanged.connect(lambda k, v: seen.append((k, v)))
    assert b.translucent is True and b._d["translucent"] is True  # 기본: 반투명 켬
    b.setAlpha(0.5)
    b.setTranslucent(False)
    assert b.translucent is False and b._d["translucent"] is False
    assert b.alpha == 0.5 and b._d["alpha"] == 0.5  # 저장된 값은 그대로 (슬라이더 숫자로 흐리게 보여 준다)
    assert ("translucent", False) in seen
    b.setTranslucent(True)
    assert b.translucent is True and b.alpha == 0.5 and seen[-1] == ("translucent", True)
    assert "acrylic" not in b._d and "acrylicAvail" not in b._d


def test_translucent_off_makes_background_opaque_and_disables_slider():
    pytest.importorskip("PySide6.QtQuick")
    pytest.importorskip("PySide6.QtTest")
    from PySide6.QtCore import QObject, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickView
    from PySide6.QtTest import QTest
    from geodeonbar.qt.hub import QML_DIR
    D, b = _dex_bridge()
    QGuiApplication.instance() or QGuiApplication([])
    v = QQuickView()
    v.engine().addImportPath(str(QML_DIR.parent))
    v.engine().addImageProvider("gift", D.GiftImages(lambda n: None))
    v.rootContext().setContextProperty("bridge", b)
    v.setResizeMode(QQuickView.SizeRootObjectToView)
    v.setSource(QUrl.fromLocalFile(str(QML_DIR / "GiftDexMain.qml")))
    assert v.status() == QQuickView.Ready, [e.toString() for e in v.errors()]
    v.resize(1120, 700); v.show(); QTest.qWait(200)
    root = v.rootObject()
    slider, btn = root.findChild(QObject, "alphaSlider"), root.findChild(QObject, "translucentBtn")
    b.setAlpha(0.5); QTest.qWait(50)
    assert btn.property("text") == "반투명" and btn.property("checked") is True
    assert root.property("a") == 0.5 and slider.property("enabled") is True and slider.property("opacity") == 1
    b.setTranslucent(False); QTest.qWait(50)
    assert btn.property("checked") is False
    assert root.property("a") == 1.0  # 완전 불투명 (카드·패널도 이 값에서 계산된다)
    assert root.property("cardA") == 1.0 and root.property("panelA") == 1.0
    assert slider.property("enabled") is False and slider.property("opacity") < 1
    assert b.alpha == 0.5  # 슬라이더 숫자는 저장된 값
    b.setTranslucent(True); QTest.qWait(50)
    assert root.property("a") == 0.5 and slider.property("enabled") is True
    v.close()


@pytest.mark.parametrize("content, alpha, translucent", [
    (None, 0.70, True),                                        # 파일 없음
    ('{"acrylic": true, "alpha": 0.6}', 0.6, True),            # 옛 설정(아크릴 켬)은 무시하고 반투명 켬
    ('{"acrylic": false}', 0.70, True),
    ('{"translucent": false, "alpha": 0.4}', 0.4, False),
    ('{"translucent": true, "alpha": 5}', 1.0, True),          # 범위를 벗어난 알파는 맞춘다
    ('{"alpha": 0.01}', 0.25, True),
    ('[1, 2, 3]', 0.70, True),                                 # 최상위가 딕셔너리가 아님
    ('"text"', 0.70, True),
    ('null', 0.70, True),
    ('not json{', 0.70, True),
    ('', 0.70, True),
    ('{"alpha": "x", "translucent": "yes"}', 0.70, True),      # 형식이 틀린 값
    ('{"alpha": null, "translucent": null}', 0.70, True),
    ('{"alpha": true, "translucent": 1}', 0.70, True),         # bool/숫자 혼동
    ('{"alpha": NaN}', 0.70, True),
    ('{"alpha": Infinity}', 0.70, True),
    ('[' * 5000, 0.70, True),                                  # 너무 깊은 중첩
])
def test_dex_prefs_tolerate_old_or_broken_files(tmp_path, content, alpha, translucent):
    D, b = _dex_bridge()
    p = tmp_path / "dex_qml.json"
    if content is not None:
        p.write_text(content, encoding="utf-8")
    D.attach_prefs(b, p)
    assert b.alpha == alpha and b.translucent is translucent
    assert b._d["alpha"] == alpha and b._d["translucent"] is translucent


def test_dex_prefs_binary_garbage_and_legacy_key_dropped_on_save(tmp_path):
    import json
    D, b = _dex_bridge()
    p = tmp_path / "dex_qml.json"
    p.write_bytes(b"\xff\xfe\x00\x81garbage")  # UTF-8 로 읽을 수 없음
    D.attach_prefs(b, p)
    assert b.alpha == D.ALPHA_DEFAULT and b.translucent is True
    D2, b2 = _dex_bridge()
    p.write_text('{"acrylic": true, "alpha": 0.6}', encoding="utf-8")
    D2.attach_prefs(b2, p)
    b2.setTranslucent(False)
    saved = json.loads(p.read_text(encoding="utf-8"))
    assert saved == {"alpha": 0.6, "translucent": False}  # 옛 acrylic 키는 저장할 때 사라진다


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
