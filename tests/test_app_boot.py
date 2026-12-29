"""앱 본체(App)가 실제로 만들어지는지 확인한다. 설정 탭·성능 진단 항목이 순서 문제로 깨지면 시작할 때 오류 창이 뜬다."""
import shutil
import tkinter as tk
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


class _G:
    def grab(self):
        from geodeonbar.capture import Frame
        return Frame(Image.new("RGB", (1280, 720), (30, 30, 30)), 0, 0, 1280, 720)

    def close(self):
        pass


class _O:
    def recognize(self, img):
        return ""


def _app(tmp_path, settings_json=None):
    from geodeonbar import ui
    from geodeonbar.repository import PackRepository
    from geodeonbar.settings import Settings
    data = tmp_path / "LimbusOverlay"
    shutil.copytree(ROOT / "LimbusOverlay", data)
    if settings_json is not None:
        (data / "settings.json").write_text(settings_json, encoding="utf-8")
    return ui.App(PackRepository(data), Settings.load(data), lambda: _O(), lambda: _G(), tmp_path / "diag")


def test_app_builds_and_diag_defaults_off(tmp_path):
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")
    app = _app(tmp_path)
    try:
        assert app.telemetry.needs_prompt() and not app.telemetry.active()  # 동의 전: 측정 없음
        assert app.perf_var.get() is False
        assert app.telemetry._thread is None
        app.root.update()
    finally:
        app.close()


def test_app_builds_with_old_settings_file(tmp_path):
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")
    app = _app(tmp_path, '{"alpha": 0.7, "overlay_side": "right", "unknown_old_key": 1}')
    try:
        assert app.settings.overlay_side == "right" and not app.telemetry.active()
    finally:
        app.close()


def test_qt_checkbox_saves_setting(tmp_path, monkeypatch):
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")
    from geodeonbar import qthub
    monkeypatch.setattr(qthub, "available", lambda: True)
    app = _app(tmp_path)
    try:
        assert app.qt_var.get() is False and app.settings.qt_tools is False  # 기본은 꺼짐
        app.qt_var.set(True); app._on_qt_toggle()
        from geodeonbar.settings import Settings
        assert Settings.load(app.settings.path.parent).qt_tools is True  # 파일에 저장된다
        app.qt_var.set(False); app._on_qt_toggle()
        assert Settings.load(app.settings.path.parent).qt_tools is False
    finally:
        app.close()


def test_qt_checkbox_blocked_without_pyside(tmp_path, monkeypatch):
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")
    from geodeonbar import qthub
    monkeypatch.setattr(qthub, "available", lambda: False)
    app = _app(tmp_path)
    try:
        app.qt_var.set(True); app._on_qt_toggle()
        assert app.qt_var.get() is False and app.settings.qt_tools is False
    finally:
        app.close()
