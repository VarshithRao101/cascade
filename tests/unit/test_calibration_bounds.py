"""Statistical code is tested against synthetic data with known truth (docs/21)."""

import math
import random

import pytest

from certcascade.calibration.bounds import (
    binom_cdf,
    certify,
    clopper_pearson_ucb,
    p_value,
)
from certcascade.calibration.ltt import fixed_sequence


def test_binom_cdf_matches_direct_sum():
    n, p = 40, 0.13
    for k in (0, 3, 10, 39):
        direct = sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))
        assert binom_cdf(k, n, p) == pytest.approx(direct, rel=1e-9)


def test_known_sample_sizes_from_docs08():
    # docs/08 §3: eps=0.05, delta=0.1 needs ~290 with true risk 2.5% (80% power).
    assert certify(k=0, n=45, epsilon=0.05, delta=0.1)[0]  # 0.95^45 = 0.099
    assert not certify(k=0, n=44, epsilon=0.05, delta=0.1)[0]


def test_ucb_equivalence_with_test():
    for k, n in [(0, 100), (3, 200), (12, 300)]:
        ucb = clopper_pearson_ucb(k, n, 0.1)
        assert binom_cdf(k, n, ucb) == pytest.approx(0.1, abs=1e-6)
        assert certify(k, n, ucb + 1e-4, 0.1)[0] and not certify(k, n, ucb - 1e-4, 0.1)[0]


def test_validity_under_worst_case_null():
    """True risk exactly eps: certification must happen in <= delta of draws."""
    rng = random.Random(1)
    eps, delta, n, trials = 0.05, 0.1, 300, 4000
    hits = 0
    for _ in range(trials):
        k = sum(rng.random() < eps for _ in range(n))
        hits += certify(k, n, eps, delta)[0]
    rate = hits / trials
    # binomial sd of the estimate ~0.005; allow 3 sd
    assert rate <= delta + 0.015, rate


def test_power_when_risk_is_low():
    rng = random.Random(2)
    eps, delta, n, trials = 0.05, 0.1, 300, 1000
    hits = sum(certify(sum(rng.random() < 0.02 for _ in range(n)), n, eps, delta)[0]
               for _ in range(trials))
    assert hits / trials > 0.9


def test_fixed_sequence_stops_at_first_failure():
    ps = {"a": 0.01, "b": 0.05, "c": 0.5, "d": 0.001}
    r = fixed_sequence(list("abcd"), ps.__getitem__, delta=0.1)
    assert r.certified == ["a", "b"] and r.stopped_at == 2  # 'd' is never reached


def test_fixed_sequence_family_validity():
    """10 candidates whose true risk crosses eps halfway; the FWER (certifying any
    candidate with risk > eps) must stay <= delta."""
    rng = random.Random(3)
    eps, delta, n, trials = 0.05, 0.1, 250, 1500
    true = [0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07, 0.08, 0.09, 0.10]
    bad = 0
    for _ in range(trials):
        ks = [sum(rng.random() < r for _ in range(n)) for r in true]
        res = fixed_sequence(list(range(10)), lambda i, ks=ks: p_value(ks[i], n, eps), delta)
        bad += any(true[i] >= eps for i in res.certified)
    assert bad / trials <= delta + 0.02, bad / trials


def test_lcb_below_rate_and_monotone():
    from certcascade.calibration.bounds import clopper_pearson_lcb

    assert clopper_pearson_lcb(0, 100, 0.05) == 0.0
    lo = clopper_pearson_lcb(10, 100, 0.05)
    assert 0.04 < lo < 0.10 and clopper_pearson_lcb(20, 100, 0.05) > lo
