"""P5 part 5.3: bounded-loss p-values and N2 session calibration."""

import random

import pytest

from certcascade.calibration.bounds import bounded_p_value, hb_p_value, wsr_p_value
from certcascade.calibration.fit import CalPoint
from certcascade.calibration.session_fit import (
    Session,
    SessionWorld,
    build_sessions,
    calibrate_sessions,
    replay_session,
)
from certcascade.router.policy import TaskPolicy
from certcascade.router.session import SessionParams

EX = ["s", "l"]
TP = {"t": TaskPolicy("t", EX, [5.0], margin=False)}
WORLD = SessionWorld({"s": 1e-6, "l": 1e-5}, {"s": 1e-7, "l": 1e-6}, EX, drift_down=1.0,
                     drift_up=0.0)


def pt(i, score, s_ok=1):
    return CalPoint(f"p{i}", "t", score, 0.0, {"s": s_ok, "l": 1}, {"s": 1.0, "l": 10.0})


@pytest.mark.parametrize("f", [lambda x: hb_p_value(x, 0.05),
                               lambda x: wsr_p_value(x, 0.05, 0.1),
                               lambda x: bounded_p_value(x, 0.05, 0.1)])
def test_bounded_p_values_valid_and_powerful(f):
    rng = random.Random(0)
    null = sum(f([float(rng.random() < 0.05) for _ in range(150)]) <= 0.1 for _ in range(400))
    assert null / 400 <= 0.12  # type-I error at the boundary (Monte Carlo slack)
    alt = sum(f([float(rng.random() < 0.01) for _ in range(400)]) <= 0.1 for _ in range(100))
    assert alt / 100 >= 0.8


def test_replay_counts_switch_drift_and_cache_loss():
    s = Session("x", [pt(0, 9.0), pt(1, 1.0), pt(2, 1.0)], [100, 100, 100])
    o = replay_session(s, TP, SessionParams(), WORLD)
    # strong first, then down (drift_down=1 spoils turn 2), then stays small
    assert o.switches == 1 and o.turn_losses == [0, 1, 0]
    # history cost: turn 2 uncached on 's' (100 tok), turn 3 cached (200 tok)
    assert o.cost == pytest.approx(10 + 1 + 100 * 1e-6 + 1 + 200 * 1e-7)
    pinned = replay_session(s, TP, SessionParams(pinned=True), WORLD)
    assert pinned.switches == 0 and pinned.loss == 0.0


def test_build_sessions_partition_items_by_task():
    pts = [pt(i, (i * 37) % 10) for i in range(50)]
    ss = build_sessions(pts, {}, seed=1, min_turns=3, max_turns=5)
    ids = [p.item_id for s in ss for p in s.turns]
    assert len(ids) == len(set(ids)) and all(3 <= len(s.turns) <= 5 for s in ss[:-1])


def _world_sessions(n, rng, drift):
    out = []
    for k in range(n):
        base = rng.uniform(0, 10)
        turns = [pt(f"{k}-{t}", min(10, max(0, base + rng.gauss(0, 1.5))),
                    s_ok=int(rng.random() < 0.97)) for t in range(4)]
        out.append(Session(f"s{k}", turns, [50] * 4))
    return out


def test_calibration_certifies_without_drift_and_falls_back_with_heavy_drift():
    rng = random.Random(3)
    w0 = SessionWorld(WORLD.input_price, WORLD.cached_price, EX, 0.0, 0.0)
    sp = calibrate_sessions(_world_sessions(400, rng, 0), _world_sessions(600, rng, 0), TP, w0,
                            0.05, 0.1)
    assert sp.certified and not sp.params.fallback_strongest
    w1 = SessionWorld(WORLD.input_price, WORLD.cached_price, EX, 1.0, 1.0)
    sp1 = calibrate_sessions(_world_sessions(100, rng, 1), _world_sessions(60, rng, 1), TP, w1,
                             0.01, 0.1)
    assert not sp1.certified and sp1.params.fallback_strongest
