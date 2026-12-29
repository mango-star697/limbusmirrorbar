import tkinter as tk

import pytest

from geodeonbar import levelup as L
from geodeonbar.levelupui import LevelUpWindow
from geodeonbar.settings import Settings


@pytest.fixture
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("화면 없음")
    r.withdraw()
    yield r
    r.destroy()


def test_inputs_are_saved_and_restored(root):
    saved = []
    w = LevelUpWindow(root, 1.0, on_save=saved.append)
    w.cur.set("10"), w.tgt.set("30"), w.own[3].set("5"), w.mode.set(L.MODES[1][0])
    w.compute()
    st = saved[-1]
    assert st["cur"] == "10" and st["tgt"] == "30" and st["own"][3] == "5" and st["mode"] == L.MODES[1][0]
    w.close()
    w2 = LevelUpWindow(root, 1.0, state=st)
    assert (w2.cur.get(), w2.tgt.get(), w2.own[3].get(), w2.mode.get()) == ("10", "30", "5", L.MODES[1][0])
    w2.close()


def test_bad_saved_values_fall_back(root):
    w = LevelUpWindow(root, 1.0, state={"cur": "abc", "own": ["1"], "mode": "zzz", "tgt": "40"})
    assert w.cur.get() == "1" and w.tgt.get() == "40" and w.own[0].get() == "0" and w.mode.get() == "waste"
    w.close()


def test_finish_leveling_subtracts_used_tickets(root):
    saved = []
    w = LevelUpWindow(root, 1.0, on_save=saved.append)
    w.cur.set("1"), w.tgt.set("5")
    for v in w.own:
        v.set("100")
    w.compute()
    left = list(w._left)
    assert left != [100] * len(left)
    w.finish_leveling()
    assert [int(v.get()) for v in w.own] == left and saved[-1]["own"] == [str(n) for n in left]
    w.close()


def test_settings_levelup_roundtrip(tmp_path):
    s = Settings.load(tmp_path)
    s.levelup = {"cur": "7"}
    s.save()
    assert Settings.load(tmp_path).levelup == {"cur": "7"}
