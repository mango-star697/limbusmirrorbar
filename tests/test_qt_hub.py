import json
import os
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("psutil")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
from geodeonbar import qthub  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "LimbusOverlay"


def _wait(h, pred, timeout=20):
    seen = []
    end = time.time() + timeout
    while time.time() < end:
        h.drain(seen.append)
        if pred(seen):
            return seen
        time.sleep(0.05)
    raise AssertionError(f"timeout, got {seen}")


@pytest.fixture()
def hub():
    h = qthub.HubClient("software")
    yield h
    h.stop()


def test_hub_open_all_tools_no_duplicates_read_roundtrip_and_cleanup(hub, tmp_path):
    jp = tmp_path / "j.json"
    assert hub.open("jeongga", path=str(jp))
    _wait(hub, lambda s: any(e.get("evt") == "opened" and e["tool"] == "jeongga" for e in s))
    assert hub.open("levelup", state={"cur": "3", "tgt": "9", "exp": "0", "own": ["1"] * 4, "mode": "waste", "undo": None})
    assert hub.open("dex", data_dir=str(DATA), user_icon_dir="", prefs=str(tmp_path / "dex.json"))
    assert hub.open("mini", prefs=str(tmp_path / "mini.json"))
    ev = _wait(hub, lambda s: {e.get("tool") for e in s if e.get("evt") == "opened"} >= {"levelup", "dex", "mini"})
    assert not [e for e in ev if e.get("evt") == "error"], ev
    pid = hub.proc.pid
    # 이미 떠 있는 도구를 또 열어도 허브는 하나, 창도 새로 만들지 않는다 (opened 가 다시 오지 않는다)
    assert hub.open("levelup", state={})
    time.sleep(1.0)
    more = []
    hub.drain(more.append)
    assert not [e for e in more if e.get("evt") == "opened"] and hub.proc.pid == pid
    import psutil
    kids = [p for p in psutil.Process().children(recursive=True) if "geodeonbar.qt.hub" in " ".join(p.cmdline())]
    assert len(kids) == 1
    # 읽기: 요청 -> 앱으로 evt, 결과 -> 입력 반영 (못 읽은 값은 그대로)
    hub.send({"cmd": "read_result", "what": "pass", "rd": {"is_pass_screen": True, "level": 12, "xp": None, "paid": True}})
    time.sleep(1.2)
    hub.send({"cmd": "close", "tool": "jeongga"})
    _wait(hub, lambda s: any(e.get("evt") == "closed" and e["tool"] == "jeongga" for e in s))
    st = json.loads(jp.read_text(encoding="utf-8"))
    assert str(st["level"]) == "12" and st["paid"] == "paid"
    hub.stop()
    assert not psutil.pid_exists(pid) or psutil.Process(pid).status() == psutil.STATUS_ZOMBIE


def test_hub_exits_when_app_connection_drops(hub):
    import psutil
    assert hub.open("levelup", state={})
    _wait(hub, lambda s: any(e.get("evt") == "opened" for e in s))
    pid = hub.proc.pid
    if sys.platform == "win32":  # Windows 의 연결 번호는 소켓 핸들이라 os.dup 이 안 된다 -> 앱 쪽 연결을 그냥 닫는다
        hub._conn.close()
    else:
        import socket
        sk = socket.socket(fileno=os.dup(hub._conn.fileno()))
        sk.shutdown(socket.SHUT_RDWR)  # 앱이 비정상 종료된 것처럼 연결만 끊는다 (프로세스 종료 때 OS 가 하는 일과 같다)
    end = time.time() + 10
    while time.time() < end and psutil.pid_exists(pid) and psutil.Process(pid).status() != psutil.STATUS_ZOMBIE:
        time.sleep(0.1)
        if hub.proc.poll() is not None:
            break
    assert hub.proc.poll() is not None


def test_one_tool_failure_does_not_stop_others(hub, tmp_path):
    assert hub.open("levelup", state={})
    _wait(hub, lambda s: any(e.get("evt") == "opened" for e in s))
    assert hub.open("dex", data_dir=str(tmp_path / "nope"), prefs="")  # 자료가 없는 폴더 -> 이 도구만 실패하거나 빈 목록으로 열린다
    _wait(hub, lambda s: any(e.get("tool") == "dex" for e in s))
    assert hub.alive()
    hub.send({"cmd": "close", "tool": "levelup"})
    _wait(hub, lambda s: any(e.get("evt") == "closed" and e["tool"] == "levelup" for e in s))
