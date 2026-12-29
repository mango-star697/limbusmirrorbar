import json
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from geodeonbar import telemetry as T
from geodeonbar.settings import Settings


def mk(tmp_path, **kw):
    s = Settings(path=tmp_path / "settings.json")
    for k, v in kw.items():
        setattr(s, k, v)
    clock = SimpleNamespace(t=0.0)
    src = lambda: {"mem": 200.0, "cpu": 3.0, "threads": 12, "handles": 300}  # noqa: E731
    ctx = lambda: {"app_version": "0.2.18", "ram_total": 16 * 1024 ** 3, "scale_pct": 150, "qml": False, "ocr": True}  # noqa: E731
    t = T.Telemetry(s, tmp_path / "telemetry.json", ctx, source=src, clock=lambda: clock.t, interval=0.01)
    return t, s, clock


def fill(t, clock, minutes=30):
    for i in range(minutes):
        clock.t = i * 60.0
        t.sample_once()
    clock.t = minutes * 60.0


def test_default_is_off_and_prompts(tmp_path):
    t, s, _ = mk(tmp_path)
    assert s.diag_agreed is False and t.needs_prompt() and not t.active()
    assert t.start() is False and t._thread is None  # 측정 스레드조차 없다
    t.sample_once()
    assert t.stats.n == 0 and t.build_payload() is None


def test_no_thread_or_network_without_consent(tmp_path, monkeypatch):
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: pytest.fail("network"))
    before = {x.name for x in threading.enumerate()}
    t, s, _ = mk(tmp_path)
    t.start(); t.on_close()
    assert {x.name for x in threading.enumerate()} == before


def test_consent_persists_and_reprompts_on_policy_bump(tmp_path, monkeypatch):
    t, s, _ = mk(tmp_path)
    t.set_consent(True)
    t.stop()
    s2 = Settings.load(tmp_path)
    assert s2.diag_agreed and s2.diag_decided and s2.diag_policy_version == T.POLICY_VERSION
    t2 = T.Telemetry(s2, tmp_path / "telemetry.json", lambda: {})
    assert not t2.needs_prompt() and t2.active()
    monkeypatch.setattr(T, "POLICY_VERSION", T.POLICY_VERSION + 1)  # 항목/목적이 바뀜
    assert t2.needs_prompt() and not t2.active()  # 다시 동의하기 전에는 수집 중단


def test_decline_is_remembered_without_collecting(tmp_path):
    t, s, _ = mk(tmp_path)
    t.set_consent(False)
    assert s.diag_decided and not s.diag_agreed and not t.needs_prompt() and not t.active()


def test_withdraw_deletes_pending_and_stops(tmp_path):
    t, s, clock = mk(tmp_path)
    t.set_consent(True)
    t.stop()
    fill(t, clock)
    t.pending_path.write_text("{}")
    t.withdraw()
    assert not t.pending_path.exists() and t.stats.n == 0 and not t.active() and t._thread is None
    assert t.preview_text().startswith("참여하지 않는")


def test_payload_fields_match_contract_and_server(tmp_path):
    t, s, clock = mk(tmp_path)
    t.set_consent(True); t.stop()
    fill(t, clock)
    p = t.build_payload()
    contract = json.loads((Path(__file__).parent.parent / "docs" / "report-contract.json").read_text(encoding="utf-8"))
    assert list(p) == list(T.PAYLOAD_FIELDS) == contract["fields"]
    assert contract["policy_version"] == T.POLICY_VERSION
    assert p["windows"] in ("win10", "win11", "other") and p["ram_bucket"] == "16to31" and p["scale_pct"] == 150
    assert p["runtime_bucket"] == "3to6h" or p["runtime_bucket"] == "lt1h"
    assert p["mem_avg_mb"] == 200.0 and p["threads_max"] == 12


def test_user_text_covers_exactly_the_collected_fields():
    assert T.item_fields() == set(T.PAYLOAD_FIELDS)  # 안내문에 없는 항목을 보내지 않고, 안내한 항목은 실제로 있다
    text = T.consent_text()
    for name, _d, _f in T.ITEMS:
        assert name in text
    for forbidden in T.NOT_COLLECTED:
        assert forbidden in text
    assert "30일" in text and "미국" in text and "동의하지 않아도" in text


def test_payload_has_no_identifying_data(tmp_path, monkeypatch):
    import getpass, socket
    monkeypatch.setattr(getpass, "getuser", lambda: "SECRETUSER")
    monkeypatch.setattr(socket, "gethostname", lambda: "SECRETPC")
    t, s, clock = mk(tmp_path)
    t.set_consent(True); t.stop(); fill(t, clock)
    blob = json.dumps(t.build_payload()) + t.preview_text() + T.consent_text()
    for bad in ("SECRETUSER", "SECRETPC", "C:\\", "/home", "Users"):
        assert bad not in blob


def test_preview_is_exactly_the_payload(tmp_path):
    t, s, clock = mk(tmp_path)
    t.set_consent(True); t.stop(); fill(t, clock)
    pv = t.preview_text()
    assert json.loads(pv[pv.index("{"):]) == t.build_payload()


def test_short_runs_make_no_report(tmp_path):
    t, s, clock = mk(tmp_path)
    t.set_consent(True); t.stop(); fill(t, clock, minutes=5)
    assert t.build_payload() is None


def test_send_blocked_while_transmission_disabled(tmp_path, monkeypatch):
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: pytest.fail("network"))
    assert T.TRANSMISSION_ENABLED is False and T.ENDPOINT == ""
    t, s, clock = mk(tmp_path)
    t.set_consent(True); t.stop(); fill(t, clock)
    assert t.on_close() == "disabled"
    assert t.pending_path.exists()  # 이 PC 에만 저장


def _ready(tmp_path, monkeypatch, endpoint="https://example.test/api/ingest"):
    monkeypatch.setattr(T, "TRANSMISSION_ENABLED", True)
    monkeypatch.setattr(T, "ENDPOINT", endpoint)
    t, s, clock = mk(tmp_path)
    t.set_consent(True); t.stop(); fill(t, clock)
    t.pending_path.write_text(json.dumps({"pending": t.build_payload()}))
    return t


class _R:
    def __init__(s, st=200): s.status = st
    def __enter__(s): return s
    def __exit__(s, *a): return False


def test_send_rules(tmp_path, monkeypatch):
    t = _ready(tmp_path, monkeypatch)
    calls = []
    ok = lambda req, timeout: (calls.append(req), _R())[1]  # noqa: E731
    assert t.send_pending(ok) == "sent" and not t.pending_path.exists()
    assert json.loads(calls[0].data)["policy_version"] == T.POLICY_VERSION
    for _ in range(2):  # 하루 최대 2회
        t.pending_path.write_text(json.dumps({"pending": {"x": 1}}))
        r = t.send_pending(ok)
    assert r == "daily_limit" and len(calls) == 2


def test_send_failure_no_retry_loop_and_cap(tmp_path, monkeypatch):
    t = _ready(tmp_path, monkeypatch)
    n = []
    def boom(req, timeout):
        n.append(1); raise OSError("down")
    assert t.send_pending(boom) == "failed" and len(n) == 1  # 한 번 호출에 한 번만 시도
    t.send_pending(boom); t.send_pending(boom)
    assert t.send_pending(boom) == "gave_up" and len(n) == 3


def test_send_requires_https_and_consent(tmp_path, monkeypatch):
    t = _ready(tmp_path, monkeypatch, endpoint="http://insecure.test/x")
    assert t.send_pending(lambda *a, **k: pytest.fail("net")) == "bad_endpoint"
    t2 = _ready(tmp_path, monkeypatch)
    t2.settings.diag_agreed = False
    assert t2.send_pending(lambda *a, **k: pytest.fail("net")) == "no_consent"


def test_growth_slope_after_warmup():
    st = T.Stats()
    for i in range(0, 7200, 60):  # 2시간, 시간당 +30MB
        st.add(float(i), {"mem": 100 + 30 * i / 3600, "cpu": 1, "threads": 1, "handles": 1})
    assert abs(st.growth_per_hour() - 30) < 0.5
    flat = T.Stats()
    for i in range(0, 3600 * 2, 60):
        flat.add(float(i), {"mem": 200, "cpu": 1, "threads": 1, "handles": 1})
    assert abs(flat.growth_per_hour()) < 0.01


def test_buckets():
    assert T.ram_bucket(4 * 1024 ** 3) == "lt8" and T.ram_bucket(7.9 * 1024 ** 3) == "8to15" and T.ram_bucket(64 * 1024 ** 3) == "32plus"
    assert T.scale_bucket(96 / 96 * 100) == 100 and T.scale_bucket(133) == 0 and T.scale_bucket(149) == 150
    assert T.runtime_bucket(10) == "lt1h" and T.runtime_bucket(13 * 3600) == "gt12h"


def test_dialog_default_unchecked_and_close_means_decline():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    from geodeonbar.telemetry_ui import ConsentDialog
    got = []
    d = ConsentDialog(root, got.append)
    assert d.var.get() is False and str(d.yes["state"]) == "disabled"
    d.win.protocol("WM_DELETE_WINDOW")  # 창 닫기 = 미동의
    d._finish(False)
    assert got == [False]
    d2 = ConsentDialog(root, got.append)
    d2.var.set(True); d2._sync(); d2._finish(True)
    assert got == [False, True]
    root.destroy()
