import itertools
import random
import time

import pytest

from geodeonbar import levelup as L


@pytest.mark.parametrize("cur,tgt,exp,want", [
    (1, 2, 0, 10), (1, 3, 0, 22), (1, 3, 5, 17), (29, 31, 0, 8798), (45, 50, 0, 37065), (50, 55, 0, 40780),
    (55, 60, 0, 44765), (60, 65, 0, 48960), (64, 65, 0, 9792), (65, 65, 0, 0)])
def test_required_exp_table(cur, tgt, exp, want):
    assert L.required_exp(cur, tgt, exp) == want


def test_required_exp_validation():
    for bad in ((0, 5, 0), (5, 66, 0), (6, 5, 0), (5, 6, -1), (5, 6, 27), (65, 65, 1), (5.5, 6, 0)):
        with pytest.raises(L.InputError):
            L.required_exp(*bad)
    assert L.required_exp(5, 5, 0) == 0
    assert L.EXP_PER_LEVEL[30] < L.EXP_PER_LEVEL[29]  # 데이터 특성: 보정하지 않는다


def brute(need, owned, mode, exps=(50, 200, 1000, 3000)):
    best = None
    for use in itertools.product(*[range(min(o, need // e + 2) + 1) for o, e in zip(owned, exps)]):
        got = sum(u * e for u, e in zip(use, exps))
        if got < need:
            continue
        ex, n = got - need, sum(use)
        if mode == "waste":
            key = (ex, n)
        elif mode == "count":
            key = (n, ex)
        else:
            key = (use[3], use[2], use[1], use[0], ex)
        if best is None or key < best[0]:
            best = (key, use)
    return best


def test_matches_brute_force():
    rnd = random.Random(7)
    for _ in range(400):
        owned = [rnd.randint(0, 12) for _ in range(4)]
        need = rnd.randint(1, 20000)
        for mode in ("waste", "count", "keep"):
            b = brute(need, owned, mode)
            c = L.best_combo(need, owned, mode)
            if b is None:
                assert not c.ok and c.shortage == need - c.owned_exp and c.use == owned
            else:
                assert c.ok
                got = tuple(c.use)
                bk = b[1]
                ex_b = sum(u * e for u, e in zip(bk, (50, 200, 1000, 3000))) - need
                if mode == "waste":
                    assert (c.excess, c.total_used) == (ex_b, sum(bk))
                elif mode == "count":
                    assert (c.total_used, c.excess) == (sum(bk), ex_b)
                else:
                    assert got == bk, (need, owned, mode, got, bk)


def test_greedy_would_fail_but_dp_ok():
    # 목표 1200: 1000+200 = 1200 (낭비 0). 3000 하나만 쓰면 낭비 1800
    c = L.best_combo(1200, [0, 1, 1, 5], "waste")
    assert c.use == [0, 1, 1, 0] and c.excess == 0


def test_shortage_and_states():
    c = L.best_combo(10000, [10, 5, 2, 1], "waste")  # 500+1000+2000+3000 = 6500
    assert not c.ok and c.shortage == 3500 and c.owned_exp == 6500 and c.left == [0, 0, 0, 0]
    z = L.best_combo(0, [1, 1, 1, 1])
    assert z.ok and z.total_used == 0 and z.excess == 0


def test_modes_differ():
    owned = [100, 100, 100, 100]
    w, k, h = (L.best_combo(2950, owned, m) for m in ("waste", "count", "keep"))
    assert w.excess == 0 and k.total_used <= w.total_used
    assert h.use[3] == 0 and h.use[2] <= 3  # 4등급은 아껴 쓴다


def test_huge_inputs_are_fast():
    t = time.time()
    c = L.best_combo(L.required_exp(1, 65, 0), [10 ** 6, 10 ** 6, 10 ** 6, 10 ** 6], "waste")
    for m in ("count", "keep"):
        L.best_combo(L.required_exp(1, 65, 0), [50000, 20000, 9999, 12345], m)
    assert c.ok and time.time() - t < 3


def test_single_tier_and_extensible_tiers():
    s = L.single_tier_counts(8798)
    assert [(x.count, x.excess) for x in s] == [(176, 2), (44, 2), (9, 202), (3, 202)]
    tickets = [("V", 7), ("W", 30)]
    c = L.best_combo(100, [10, 10], "waste", tickets)
    assert c.ok and c.excess == 0  # 7*10 + 30 = 100
