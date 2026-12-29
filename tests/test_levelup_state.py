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


def test_apply_exp_carries_over_like_game():
    assert L.apply_exp(1, 0, 10) == (2, 0)
    assert L.apply_exp(1, 5, 10) == (2, 5)  # 초과 5 는 다음 레벨 경험치로 이월
    assert L.apply_exp(1, 0, 10 + 12 + 3) == (3, 3)  # 한 번에 두 레벨
    assert L.apply_exp(64, 0, 99999) == (65, 0)  # 최대 레벨은 경험치 0
    assert L.apply_exp(5, 3, 0) == (5, 3)


def test_finish_updates_level_and_tickets_together_then_undo(root):
    saved = []
    w = LevelUpWindow(root, 1.0, on_save=saved.append)
    w.cur.set("1"), w.tgt.set("5"), w.exp.set("2")
    for v in w.own:
        v.set("100")
    w.compute()
    before = w._snapshot()
    gain, left = w._gain, list(w._left)
    lv, xp = L.apply_exp(1, 2, gain)
    w.finish_leveling()
    assert (int(w.cur.get()), int(w.exp.get())) == (lv, xp) and lv >= 5
    assert [int(v.get()) for v in w.own] == left
    last = saved[-1]  # 레벨과 티켓이 같은 저장에 들어간다
    assert (last["cur"], last["exp"], last["own"]) == (str(lv), str(xp), [str(n) for n in left]) and last["undo"] == before
    # 같은 추천 조합으로 또 누르면 아무 일도 없다 (현재 레벨이 올라 추천이 비었다)
    after = w._snapshot()
    w.finish_leveling()
    assert w._snapshot() == after and w._undo == before
    # 실행 취소
    w.undo_leveling()
    assert w._snapshot() == before and w._undo is None and saved[-1]["undo"] is None
    w.undo_leveling()
    assert w._snapshot() == before
    w.close()


def test_undo_survives_reopen(root):
    saved = []
    w = LevelUpWindow(root, 1.0, on_save=saved.append)
    w.cur.set("1"), w.tgt.set("5")
    for v in w.own:
        v.set("100")
    w.compute()
    before = w._snapshot()
    w.finish_leveling()
    w.close()
    w2 = LevelUpWindow(root, 1.0, state=saved[-1])
    w2.undo_leveling()
    assert w2._snapshot() == before
    w2.close()
