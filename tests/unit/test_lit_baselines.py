"""D-119 literature baselines: RACER-style score-router certification and CRC selection."""

from certcascade.calibration.fit import CalPoint
from certcascade.evalkit.lit_baselines import ScoreRouter, crc_policy, racer_policy


def _pts(n: int, weak_wrong: set[int], prefix: str = "c") -> list[CalPoint]:
    return [CalPoint(f"{prefix}{i}", "math", score=i % 10, uncertainty=0.0,
                     correct={"w": int(i not in weak_wrong), "s": 1},
                     cost={"w": 0.001, "s": 0.01}) for i in range(n)]


def test_racer_sends_everything_to_a_perfect_weak_model():
    tr, cal = _pts(200, set(), "t"), _pts(300, set())
    scores = {p.item_id: (i % 7) / 7 for i, p in enumerate(tr + cal)}
    r = racer_policy(tr, cal, ["w", "s"], scores, 0.05, 0.05)
    assert r.certified
    assert all(r.deliver(p)[0] == "w" for p in cal)


def test_racer_keeps_strong_when_weak_is_always_wrong():
    tr, cal = _pts(200, set(range(200)), "t"), _pts(300, set(range(300)))
    scores = {p.item_id: 0.5 for p in tr + cal}
    r = racer_policy(tr, cal, ["w", "s"], scores, 0.05, 0.05)
    assert all(r.deliver(p)[0] == "s" for p in cal)


def test_score_router_uses_threshold():
    r = ScoreRouter("w", "s", 0.5, {"a": 0.2, "b": 0.9})
    p = _pts(1, set())[0]
    assert ScoreRouter("w", "s", 0.5, {p.item_id: 0.2}).deliver(p)[0] == "w"
    assert r.executors == ["w", "s"]


def test_crc_picks_cheap_when_safe_and_strong_when_not():
    safe = crc_policy(_pts(300, set()), "math", ["w", "s"], 0.05)
    assert safe.route(9.0, 0.0)[0] == 0  # everything to the weak model
    bad = crc_policy(_pts(300, set(range(300))), "math", ["w", "s"], 0.05)
    assert bad.route(0.0, 0.0)[0] == 1  # everything to the strong model
