"""P6 part 6.4: e-process validity/power, audit allocation, drift signal."""

import random

from certcascade.certificate.monitor import (
    DRIFT_WINDOW,
    Monitor,
    MonitorState,
    bet,
    drift_z,
    update,
)
from certcascade.storage.db import Database


def _alarm_rate(true_risk, eps=0.05, alpha=0.05, horizon=600, runs=600, seed=0):
    hits = 0
    for s in range(runs):
        r = random.Random(seed + s)
        st = MonitorState("c", 1)
        hits += any(update(st, int(r.random() < true_risk), eps, alpha) for _ in range(horizon))
    return hits / runs


def test_false_alarms_bounded_by_alpha_at_and_below_eps():
    assert _alarm_rate(0.05) <= 0.05
    assert _alarm_rate(0.02) <= 0.01


def test_detects_a_risk_jump():
    assert _alarm_rate(0.20, runs=200) >= 0.95


def test_bet_is_zero_while_evidence_is_below_eps():
    st = MonitorState("c", 1, n=100, losses=1)
    assert bet(st, 0.05) == 0.0
    st2 = MonitorState("c", 1, n=20, losses=8)
    assert 0 < bet(st2, 0.05) <= 0.5 / 0.05


def test_targeted_allocation_prefers_uncertain_cells_and_uniform_ablation():
    m = Monitor(Database(":memory:"), 0.05, audit_rate=0.05)
    st = MonitorState("c", 1)
    tight = m.audit_probability(st, cell_n=2000, cell_k=40)
    loose = m.audit_probability(st, cell_n=50, cell_k=1)
    assert loose > tight
    u = Monitor(Database(":memory:"), 0.05, audit_rate=0.05, targeted=False)
    assert u.audit_probability(st, 50, 1) == u.audit_probability(st, 2000, 40) == 0.05


def test_drift_signal_boosts_audits_only_after_a_baseline():
    m = Monitor(Database(":memory:"), 0.05, audit_rate=0.05)
    for _ in range(DRIFT_WINDOW):
        m.observe("c", 1, failed_check=False)
    for _ in range(DRIFT_WINDOW):
        st = m.observe("c", 1, failed_check=True)
    assert drift_z(st) > 3
    calm = MonitorState("c", 1)
    assert m.audit_probability(st, 300, 6) > m.audit_probability(calm, 300, 6)


def test_state_persists():
    db = Database(":memory:")
    m = Monitor(db, 0.05)
    st = m.load("c", 1)
    m.record_audit(st, "q1", 1, "ground_truth", 0.0, "test")
    again = m.load("c", 1)
    assert again.n == 1 and again.losses == 1
    assert db.query("SELECT COUNT(*) FROM audits")[0][0] == 1
