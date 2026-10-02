"""Calibration fit tested on synthetic worlds with known truth."""

import random

from certcascade.calibration.fit import CalPoint, calibrate, calibrate_family, evaluate_policy
from certcascade.router.policy import CalibratedPolicy, TaskPolicy

EX = ["small", "mid", "strong"]
COST = {"small": 0.001, "mid": 0.01, "strong": 0.1}


def world(n: int, seed: int, task: str = "math") -> list[CalPoint]:
    """Score is informative: P(small correct) falls with score, mid less so, strong ~always."""
    rng = random.Random(seed)
    pts = []
    for i in range(n):
        s = rng.uniform(0, 10)
        correct = {"small": int(rng.random() < 1 - s / 10),
                   "mid": int(rng.random() < 1 - s / 25),
                   "strong": int(rng.random() < 0.98)}
        pts.append(CalPoint(f"{task}{seed}-{i}", task, s, 0.0, correct, dict(COST)))
    return pts


def test_route_and_margin():
    p = TaskPolicy("t", EX, [3.0, 6.0])
    assert p.route(1.0) == (0, False) and p.route(3.0) == (1, False) and p.route(9) == (2, False)
    assert p.route(2.8, uncertainty=0.5) == (1, True)  # within u of the 3.0 cut -> up
    assert p.band(1) == "3.00-6.00"


def test_policy_roundtrip(tmp_path):
    cp = CalibratedPolicy({"math": TaskPolicy("math", EX, [2.0, 7.5], certified=True)}, "est-x")
    cp.save(tmp_path / "p.json")
    assert CalibratedPolicy.load(tmp_path / "p.json").to_dict() == cp.to_dict()


def test_family_certifies_and_saves_cost():
    pol = calibrate_family(world(800, 1), world(600, 2), EX, epsilon=0.05, delta_family=0.1)
    assert pol.certified and pol.k <= 0.05 * pol.n
    k, cost, idx = evaluate_policy(world(600, 2), pol)
    assert cost < COST["strong"] * 0.9  # cheaper than strong-only
    assert any(i < 2 for i in idx)


def test_uninformative_score_falls_back_safely():
    rng = random.Random(5)

    def junk(n, seed):
        r = random.Random(seed)
        return [CalPoint(f"j{seed}-{i}", "x", r.uniform(0, 10), 0.0,
                         {"small": int(r.random() < 0.3), "mid": int(r.random() < 0.4),
                          "strong": 1}, dict(COST)) for i in range(n)]

    pol = calibrate_family(junk(400, rng.randint(0, 99)), junk(300, 7), EX, 0.05, 0.1)
    # With a useless score the policy may only spend the ε budget on a small slice of
    # traffic; it must stay certified, mostly strong, and within ε on fresh data.
    k, _, idx = evaluate_policy(junk(20000, 11), pol)
    assert pol.certified
    assert sum(i == 2 for i in idx) / len(idx) > 0.85
    assert k / 20000 <= 0.05


def test_guarantee_holds_on_fresh_data_repeatedly():
    """Validity end to end: over many independent calibration draws, the realized excess
    risk on a large fresh test set exceeds eps in at most ~delta of draws."""
    eps, delta, viol, trials = 0.05, 0.1, 0, 40
    test = world(20000, 999)
    train = world(600, 1000)
    for t in range(trials):
        pol = calibrate_family(train, world(400, 2000 + t), EX, eps, delta)
        k, _, _ = evaluate_policy(test, pol)
        viol += (k / len(test)) > eps
    assert viol / trials <= delta + 0.1  # small-trial tolerance


def test_pooling_of_small_task_types():
    cal = world(400, 3, "math") + world(40, 4, "code") + world(30, 5, "chat")
    train = world(400, 6, "math") + world(200, 7, "code") + world(200, 8, "chat")
    cp = calibrate(train, cal, EX, 0.05, 0.1, min_family_n=100)
    assert set(cp.meta["families"]) == {"math", "pooled"}
    assert cp.for_task("code").task_type == "pooled" and cp.tasks["code"].pooled_into
    assert cp.meta["delta_per_family"] == 0.05
