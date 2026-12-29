"""정가 계산기: 화면 없는 계산 계층(jeonggamodel)이 Tkinter 창과 같은 결과를 내는지, PySide6 시험판 창이 뜨고 저장하는지."""
import json
import os
import tkinter as tk

import pytest

from geodeonbar import jeonggamodel as M
from geodeonbar import jeonggaui as U

CASES = [
    {},
    {"boxes": 300},
    {"level": "50", "xp": "3", "paid": "paid", "remain": 3, "mode": "노멀"},
    {"level": "50", "xp": "3", "paid": "free", "remain": 2, "mode": "하드 몰아서"},
    {"level": "", "xp": "", "paid": "", "mode": "하드 나눠서"},
    {"level": "10", "xp": "9", "paid": "paid", "remain": 0, "mode": "하드 나눠서", "boxes": 5},
    {"owned": {"이상": "250"}, "level": "20", "xp": "1", "paid": "free", "remain": 3},
    {"targets": [{"sinner": "이상", "kind": "E.G.O", "persona": "", "grade": ""}, {"sinner": "로쟈", "kind": "2성 인격", "persona": "", "grade": ""}],
     "owned": {"이상": "100", "로쟈": "30"}, "level": "99", "xp": "0", "paid": "paid", "remain": 3},
]


def test_shared_constants_match():
    assert M.SINNERS == U.SINNERS and M.STAR == U.STAR
    for s in M.SINNERS[:4]:
        for k in ("3성 인격", "2성 인격", "E.G.O"):
            assert M.personas_of(s, k) == U.JeonggaWindow.personas_of(s, k)


@pytest.mark.parametrize("case", range(len(CASES)))
def test_model_matches_tk_window(tmp_path, case):
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("화면 없음")
    root.withdraw()
    st = M.default_state()
    st.update(CASES[case])
    p = tmp_path / "j.json"
    p.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    try:
        w = U.JeonggaWindow(root, p, 1.0)
        w.win.update_idletasks()
        v = M.compute_view(M.load_state(p))
        assert w.h_short.get() == v.h_short and w.h_extra.get() == v.h_extra
        assert w.big.get() == v.big and w.sub.get() == v.sub and w.note.get() == v.note
        assert [x.get() for x, _t in w.box_vars] == v.box_vars and w.box_note.get() == v.box_note
        w.close()
    finally:
        root.destroy()


def test_state_roundtrip_same_file(tmp_path):
    p = tmp_path / "j.json"
    st = M.default_state()
    st["boxes"], st["level"] = 12, "33"
    M.save_state(p, st)
    assert M.load_state(p)["boxes"] == 12 and M.load_state(p)["level"] == "33"
    assert M.load_state(tmp_path / "none.json") == M.default_state()


def test_qt_window_builds_saves_and_is_responsive(tmp_path):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from geodeonbar.qt.jeongga_qt import JeonggaQt
    from geodeonbar.qt.theme_qt import QSS

    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(QSS)
    p = tmp_path / "j.json"
    w = JeonggaQt(p)
    w.resize(1120, 608)
    w.show()
    app.processEvents()
    assert w._wide is True
    w.e_boxes.setText("300")
    w.add_target()
    app.processEvents()
    assert len(w.st["targets"]) == 2 and w.st["boxes"] == "300"
    assert w.box_note.text() == "보유 상자 300개 차감"
    w.resize(700, 700)
    app.processEvents()
    assert w._wide is False  # 좁으면 한 줄 배치
    w.close()
    saved = M.load_state(p)
    assert saved["boxes"] == "300" and len(saved["targets"]) == 2  # 같은 jeongga.json 에 저장
