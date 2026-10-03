"""P6 part 6.5: gated router updates (apply only if certified on held-out data)."""

import random

from certcascade.calibration.fit import CalPoint
from certcascade.certificate.gate import gate_update, merge, propose_shift
from certcascade.router.policy import CalibratedPolicy, TaskPolicy

EX = ["s", "l"]


def world(n, seed, s_err_slope):
    r = random.Random(seed)
    out = []
    for i in range(n):
        for fam in ("a", "b"):
            sc = r.uniform(0, 10)
            slope = s_err_slope[fam]
            out.append(CalPoint(f"{fam}{i}", fam, sc, 0.0,
                                {"s": int(r.random() > slope * sc / 10), "l": 1},
                                {"s": 1.0, "l": 10.0}))
    return out


def policy(cut):
    tasks = {f: TaskPolicy(f, EX, [cut], margin=False, certified=True, epsilon=0.05,
                           delta=0.05) for f in ("a", "b")}
    return CalibratedPolicy(tasks, "est", meta={"epsilon": 0.05, "delta": 0.1,
                                               "families": {"a": ["a"], "b": ["b"]}})


def test_safe_update_accepted_unsafe_rolled_back_per_family():
    # family a: the small model is nearly perfect -> pushing traffic down is safe
    # family b: the small model fails on hard items -> pushing down is unsafe
    held = world(1500, 1, {"a": 0.01, "b": 0.6})
    old = policy(1.0)
    new = propose_shift(old, 4.0)  # cut 1.0 -> 5.0 (more traffic to 's')
    res = gate_update(new, held)
    assert res.families["a"]["certified"] and not res.families["b"]["certified"]
    assert not res.accepted and res.accepted_families == ["a"]
    merged = merge(old, new, res)
    assert merged.tasks["a"].cuts == [5.0] and merged.tasks["b"].cuts == [1.0]
    assert merged.meta["gated_update"]["accepted"] == ["a"]


def test_small_held_out_is_conservative():
    held = world(30, 2, {"a": 0.0, "b": 0.0})  # perfect, but only 30 items per family
    res = gate_update(propose_shift(policy(1.0), 1.0), held)
    assert not res.accepted  # n=30 cannot certify eps=0.05 at delta/2 even with k=0
