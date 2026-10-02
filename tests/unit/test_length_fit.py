"""N4 length calibration on synthetic worlds with known truth."""

import random

from certcascade.calibration.length_fit import (
    LengthPoint,
    _k,
    fit_family,
    fit_length,
    from_dict,
    to_dict,
)
from certcascade.concise.length_policy import CLASSES

TOK = {"L0": 15, "L1": 50, "L2": 120, "L3": 300}


def world(n, seed, accuracy_of_prediction=0.8, fam="math"):
    """Each item needs class `need`; answering shorter fails, at/above need succeeds (98%).
    The estimator predicts `need` correctly with the given probability, else off by one."""
    rng = random.Random(seed)
    pts = []
    for i in range(n):
        need = rng.choice([0, 1, 1, 2, 2, 3])
        pred = need
        if rng.random() >= accuracy_of_prediction:
            pred = min(3, max(0, need + rng.choice([-1, 1])))
        ok = rng.random() < 0.98
        correct = {c: int(ok and j >= need) for j, c in enumerate(CLASSES)}
        pts.append(LengthPoint(f"{fam}{seed}-{i}", fam, CLASSES[pred], correct, dict(TOK)))
    return pts


def test_offset_three_is_always_safe():
    pts = world(300, 1)
    assert _k(pts, 3) == 0


def test_certifies_and_shortens_with_good_predictions():
    pol = fit_family(world(500, 2, 0.95), "math", 0.05, 0.1)
    assert pol.certified and pol.offset <= 1
    test = world(20000, 3, 0.95)
    k = _k(test, pol.offset)
    assert k / len(test) <= 0.05


def test_bad_predictions_force_conservative_offset():
    good = fit_family(world(500, 4, 0.95), "m", 0.05, 0.1)
    bad = fit_family(world(500, 4, 0.40), "m", 0.05, 0.1)
    assert bad.offset >= good.offset


def test_validity_over_repeated_calibrations():
    eps, delta, viol, trials = 0.05, 0.1, 0, 40
    test = world(20000, 999, 0.7)
    for t in range(trials):
        pol = fit_family(world(400, 100 + t, 0.7), "m", eps, delta)
        viol += _k(test, pol.offset) / len(test) > eps
    assert viol / trials <= delta + 0.1


def test_families_and_roundtrip():
    pts = world(300, 5, fam="math") + world(300, 6, fam="code")
    pols = fit_length(pts, 0.05, 0.1)
    assert set(pols) == {"math", "code"} and pols["math"].delta == 0.05
    assert to_dict(from_dict(to_dict(pols))) == to_dict(pols)
    assert pols["math"].deliver("L1") in CLASSES
