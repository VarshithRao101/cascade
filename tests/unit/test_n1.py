"""P4 parts 4.2-4.5: audits, pairing, verify-and-escalate calibration, X-N1 machinery."""

import random

import pytest

from certcascade.calibration.audits import VRecord, audit, choose_pairing, coarse_band
from certcascade.calibration.fit import (
    CalPoint,
    _fast_evaluator,
    calibrate,
    candidate_cuts,
    evaluate_policy,
    simulate,
)
from certcascade.evalkit.n1_eval import composed_risk, naive_policy, replay
from certcascade.evalkit.n1_sim import run_sim
from certcascade.router.policy import TaskPolicy

EX = ["s", "m", "l"]


def _pol(**kw):
    base = dict(task_type="t", executors=EX, cuts=[3.0, 6.0], margin=False)
    base.update(kw)
    return TaskPolicy(**base)


def _pt(score, correct, vpass, cost=None):
    return CalPoint("i", "t", score, 0.0, correct, cost or {"s": 1, "m": 5, "l": 25},
                    {e: {"v": x} for e, x in vpass.items()},
                    {e: {"v": 0.5} for e in vpass})


def test_next_on_fail_and_verifier_for():
    p = _pol(verify=True, pairing={"s": "v", "m": "v"}, max_escalations=2)
    assert p.next_on_fail(0, 0) == 1 and p.next_on_fail(1, 1) == 2
    assert p.verifier_for(0) == "v" and p.verifier_for(2) is None
    assert _pol(verify=True, pairing={"s": "v"}, max_escalations=1).next_on_fail(0, 0) == 2
    assert _pol(pairing={"s": "v"}).verifier_for(0) is None  # verify off


def test_simulate_paths_and_costs():
    pol = _pol(verify=True, pairing={"s": "v", "m": "v"})
    p = _pt(1.0, {"s": 0, "m": 1, "l": 1}, {"s": 0, "m": 1})
    o = simulate(p, pol)
    assert (o.executor, o.escalations, o.verified_pass) == ("m", 1, True)
    assert o.cost == pytest.approx(1 + 0.5 + 5 + 0.5)
    o2 = simulate(_pt(1.0, {"s": 0, "m": 0, "l": 1}, {"s": 0, "m": 0}), pol)
    assert o2.executor == "l" and o2.escalations == 2 and not o2.verified_pass
    o3 = simulate(_pt(9.0, {"s": 0, "m": 0, "l": 1}, {"s": 1, "m": 1}), pol)
    assert o3.executor == "l" and o3.cost == 25  # routed straight to strongest


def test_fast_evaluator_matches_evaluate_policy():
    rng = random.Random(3)
    pts = [_pt(rng.uniform(0, 10), {e: int(rng.random() < q) for e, q in
                                     zip(EX, (0.6, 0.8, 0.95), strict=True)},
               {"s": int(rng.random() < 0.5), "m": int(rng.random() < 0.5)})
           for _ in range(200)]

    def mk(c):
        cuts, v = c
        return _pol(cuts=list(cuts), verify=v, pairing={"s": "v", "m": "v"} if v else {})

    fast = _fast_evaluator(pts, mk, EX)
    for c in rng.sample(candidate_cuts(3), 30):
        for v in (False, True):
            k, cost, _ = evaluate_policy(pts, mk((c, v)))
            fk, fcost = fast((c, v))
            assert fk == k and fcost == pytest.approx(cost)


def test_audit_counts_and_bands():
    recs = [VRecord("f", "s", "v", 1.0, 0, 1, 0.1), VRecord("f", "s", "v", 8.0, 0, 0, 0.1),
            VRecord("f", "s", "v", 5.0, 1, 0, 0.1), VRecord("f", "m", "v", 5.0, 1, 1, 0.1)]
    cells = audit(recs)
    c = cells[("f", "s", "v", "all")]
    assert (c.n_wrong, c.n_wrong_passed, c.n_right, c.n_right_failed) == (2, 1, 1, 1)
    assert c.beta == 0.5 and c.phi == 1.0 and 0.5 < c.beta_ucb <= 1.0
    assert cells[("f", "s", "v", "easy")].n == 1 and coarse_band(9.9) == "hard"
    assert audit(recs, pooled=True)[("f", "*", "v", "all")].n == 4


def _recs(ex, v, n_wrong, beta, n_right, phi, cost=0.0):
    out = []
    for i in range(n_wrong):
        out.append(VRecord("f", ex, v, 5.0, 0, int(i < beta * n_wrong), cost))
    for i in range(n_right):
        out.append(VRecord("f", ex, v, 5.0, 1, int(i >= phi * n_right), cost))
    return out


def test_pairing_prefers_acceptance_among_safe_and_skips_same_family():
    recs = (_recs("s", "strict", 100, 0.0, 400, 0.6) + _recs("s", "good", 100, 0.02, 400, 0.05)
            + _recs("s", "leaky", 100, 0.5, 400, 0.0) + _recs("s", "twin", 100, 0.0, 400, 0.0))
    pair = choose_pairing(recs, ["s", "l"], 0.05, {"s": "fam-a"}, {"twin": "fam-a"})
    assert pair["f"]["s"] == "good"  # strict is safe but rejects 60% of correct answers


def test_pairing_tier_conditional_vs_pooled():
    # v1 is great on 's' but leaky on 'm'; v2 is mediocre everywhere.
    recs = (_recs("s", "v1", 300, 0.01, 300, 0.05) + _recs("m", "v1", 30, 0.7, 300, 0.05)
            + _recs("s", "v2", 300, 0.15, 300, 0.05) + _recs("m", "v2", 30, 0.15, 300, 0.05))
    tc = choose_pairing(recs, ["s", "m", "l"], 0.05, tier_conditional=True)
    assert tc["f"] == {"s": "v1", "m": "v2"}
    glob = choose_pairing(recs, ["s", "m", "l"], 0.05, tier_conditional=False)
    assert glob["f"]["m"] == "v1"  # pooled β hides v1's blind spot on the stronger tier


def test_naive_policy_and_composed_risk():
    pol = naive_policy("t", EX, {"s": "v", "m": "v", "l": "v"}, 2)
    assert pol.verify and "l" not in pol.pairing and pol.route(0.0)[0] == 0
    p = _pt(0.0, {"s": 0, "m": 1, "l": 1}, {"s": 1, "m": 1})
    # s wrong: passes w.p. beta=0.2 (loss 1); else m right -> no loss.
    assert composed_risk([p], pol, {"v": 0.2}, {"v": 0.0}) == pytest.approx(0.2)
    row = replay([p], lambda q: pol, EX, "naive")
    assert row.silent_failure == 1.0 and row.excess == 1.0


def test_calibrate_with_pairing_certifies_and_records_mode():
    rng = random.Random(1)

    def pts(n):
        out = []
        for i in range(n):
            d = rng.random()
            correct = {"s": int(rng.random() > 0.6 * d), "m": int(rng.random() > 0.3 * d),
                       "l": 1}
            vp = {e: int(rng.random() < (0.02 if not correct[e] else 0.95)) for e in ("s", "m")}
            out.append(CalPoint(f"x{i}", "t", 10 * d, 0.0, correct,
                                {"s": 1.0, "m": 5.0, "l": 25.0},
                                {e: {"v": x} for e, x in vp.items()},
                                {e: {"v": 0.1} for e in vp}))
        return out

    pol = calibrate(pts(800), pts(800), EX, 0.05, 0.1, margin=False,
                    pairings={"t": {"s": "v", "m": "v"}})
    tp = pol.tasks["t"]
    assert tp.certified and tp.verify and tp.pairing == {"s": "v", "m": "v"}
    plain = calibrate(pts(800), pts(800), EX, 0.05, 0.1, margin=False).tasks["t"]
    test = pts(3000)
    assert evaluate_policy(test, tp)[1] < evaluate_policy(test, plain)[1]  # a cheap verifier pays


def test_simulation_n1_holds_where_composition_breaks():
    rows = run_sim(rhos=(1.0,), seeds=3, n_train=1500, n_audit=800, n_cal=800, n_test=8000)
    by = {r.method: r for r in rows}
    assert by["N1"].violations == 0
    assert max(by["global-beta"].excess) > max(by["N1"].excess)
