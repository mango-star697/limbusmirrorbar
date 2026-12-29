import tkinter as tk

import pytest

from geodeonbar import levelup as L
from geodeonbar import levelupmodel as M
from geodeonbar.levelupui import LevelUpWindow

CASES = [
    {}, {"cur": "10", "tgt": "30", "own": ["5", "5", "5", "5"]}, {"cur": "1", "tgt": "5", "exp": "2", "own": ["100"] * 4, "mode": "count"},
    {"cur": "1", "tgt": "65", "own": ["1", "0", "0", "0"], "mode": "keep"}, {"cur": "70", "tgt": "65"}, {"cur": "x"}, {"cur": "64", "tgt": "65", "own": ["0", "0", "0", "9"]},
]


@pytest.mark.parametrize("case", range(len(CASES)))
def test_model_matches_tk(case):
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("화면 없음")
    root.withdraw()
    st = M.default_state()
    st.update(CASES[case])
    st = M.sanitize(st)  # 창도 저장된 값을 이렇게 걸러 쓴다
    try:
        w = LevelUpWindow(root, 1.0, state={k: st[k] for k in M.KEYS})
        v = M.compute(st)
        if v["error"]:
            assert w.err.get() == v["error"]
        else:
            assert w.need_var.get() == f"{v['need']:,}" and w.status.get() == v["status"]
            assert w.sum_vars[0].get() == f"{v['used']:,}장" and w.sum_vars[1].get() == f"{v['gained']:,}"
            assert w.sum_titles[2].get() == v["excessTitle"] and [x.get() for x in w.single_vars] == v["singles"]
        w.close()
    finally:
        root.destroy()


def test_finish_undo_cycle_and_no_double_charge():
    st = M.default_state()
    st.update(cur="1", tgt="5", exp="2", own=["100"] * 4)
    before = M.snapshot(st)
    v = M.compute(st)
    lv, xp = L.apply_exp(1, 2, v["gain"])
    assert M.finish(st).startswith("완료")
    assert (int(st["cur"]), int(st["exp"])) == (lv, xp) and st["own"] == [str(n) for n in v["left"]] and st["undo"] == before
    after = M.snapshot(st)
    assert M.finish(st) is None and M.snapshot(st) == after  # 같은 입력으로 또 차감되지 않는다
    assert M.undo(st) and M.snapshot(st) == before and st["undo"] is None and not M.undo(st)


def test_sanitize_drops_bad_values():
    s = M.sanitize({"cur": "abc", "own": ["1"], "mode": "zzz", "tgt": "40", "undo": {"cur": "1"}})
    assert s["cur"] == "1" and s["tgt"] == "40" and s["own"] == ["0"] * 4 and s["mode"] == "waste" and s["undo"] is None
