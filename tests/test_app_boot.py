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


def test_dpi_flip_does_not_resize_loop(tmp_path, monkeypatch):
    """배율이 다른 모니터 경계에서 DPI 값이 번갈아 바뀌어도 창이 계속 다시 계산되지 않는다 (오른쪽이 늘었다 줄었다 하던 버그)."""
    from geodeonbar import winutil
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")
    app = _app(tmp_path)
    try:
        app.root.update()
        calls = []
        monkeypatch.setattr(app, "set_monitor_dpi", lambda d: calls.append(d) or True)
        seq = iter([96, 144] * 20)
        monkeypatch.setattr(winutil, "window_dpi", lambda w: next(seq))
        for _ in range(30):
            app._sync_monitor_dpi()
        assert calls == []                      # 번갈아 바뀌면 한 번도 적용하지 않는다
        monkeypatch.setattr(winutil, "window_dpi", lambda w: 144)
        for _ in range(3):
            app._sync_monitor_dpi()
        assert calls == [144]                   # 같은 값이 이어지면 한 번만 적용
        for _ in range(10):
            app._sync_monitor_dpi()
        assert calls == [144]                   # 적용 직후 3초는 다시 바꾸지 않는다
    finally:
        app.close()


def test_tools_tab_notes_do_not_drive_width(tmp_path):
    """도구 탭 안내 글이 자기 줄바꿈 폭으로 칸 너비를 키우지 않는다 (탭에 들어가면 창이 오른쪽으로 늘었다 줄었다 하던 버그)."""
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")
    app = _app(tmp_path)
    try:
        app.root.update()
        for w in (app.perf_chk.master, ):
            for c in w.winfo_children():
                if c.winfo_class() == "Label" and c.cget("wraplength") not in (0, "0"):
                    assert int(c.cget("width")) == 1, c.cget("text")
        app._on_tab("tools")
        seen = set()
        for _ in range(40):
            app.root.update()
            seen.add(app.root.winfo_width())
        assert len(seen) == 1, seen
    finally:
        app.close()
