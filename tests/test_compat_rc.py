"""v1.0.0-rc.1 호환성: 예전 설정·데이터가 그대로 읽히고, Qt 를 끄면(또는 없으면) 예전 Tkinter 창으로 돌아간다."""
import json
from pathlib import Path
from types import SimpleNamespace

from geodeonbar import qthub, telemetry
from geodeonbar.settings import Settings
from geodeonbar.ui import App


OLD = {"alpha": 0.7, "overlay_side": "right", "interval": 1.2, "auto_update": True, "levelup": {"level": "12"}, "mystery_key": 1}


def test_old_settings_file_loads_unchanged_and_diag_defaults_off(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps(OLD), encoding="utf-8")
    s = Settings.load(tmp_path)
    assert s.alpha == 0.7 and s.overlay_side == "right" and s.auto_update is True and s.levelup == {"level": "12"}
    assert s.interval == 0.8  # 예전 기본값은 새 기본값으로 (기존 동작 그대로)
    assert s.diag_agreed is False and s.diag_decided is False and s.diag_policy_version == 0 and s.qt_tools is False
    t = telemetry.Telemetry(s, tmp_path / "telemetry.json", lambda: {})
    assert t.needs_prompt() and not t.active()  # 업데이트 후 처음 켜면 동의창, 그 전까지 수집 없음


def test_save_roundtrip_keeps_existing_values(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps(OLD), encoding="utf-8")
    s = Settings.load(tmp_path); s.save()
    s2 = Settings.load(tmp_path)
    assert (s2.alpha, s2.overlay_side, s2.levelup) == (0.7, "right", {"level": "12"})


def _stub(qt_tools):
    app = SimpleNamespace(settings=SimpleNamespace(qt_tools=qt_tools, qt_render="auto"), _hub_failed=set())
    app._hub = lambda: (_ for _ in ()).throw(AssertionError("hub must not start"))
    return app


def test_tk_fallback_when_qt_tools_off(monkeypatch):
    monkeypatch.setattr(qthub, "available", lambda: True)
    assert App._hub_open(_stub(False), "dex") is False  # False -> 호출한 쪽이 예전 Tkinter 창을 연다


def test_tk_fallback_when_pyside_missing(monkeypatch):
    monkeypatch.setattr(qthub, "available", lambda: False)
    assert App._hub_open(_stub(True), "jeongga") is False


def test_release_build_does_not_include_diag_tools():
    wf = Path(__file__).parent.parent / ".github" / "workflows" / "build-exe.yml"
    txt = wf.read_text(encoding="utf-8")
    assert "longrun_monitor" not in txt and "main.py" in txt  # 사용자 배포 exe 에는 개발자용 진단 도구가 들어가지 않는다


def test_version_string_fits_server_contract():
    import re
    from geodeonbar import __version__
    assert re.fullmatch(r"\d{1,3}\.\d{1,3}\.\d{1,3}(-rc\.\d{1,2})?", __version__)  # 서버(app_version)가 받는 형식
