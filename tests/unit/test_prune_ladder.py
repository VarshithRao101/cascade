from certcascade.calibration.fit import CalPoint, prune_ladder

EX = ["t1a", "t1b", "t2a", "t3a"]


def _pts(acc: dict[str, int], cost: dict[str, float], n: int = 40) -> list[CalPoint]:
    return [CalPoint(f"i{k}", "code", 5.0, 0.0, dict(acc), dict(cost)) for k in range(n)]


def test_mid_tier_dominated_by_strongest_is_dropped():
    pts = _pts({"t1a": 1, "t1b": 1, "t2a": 0, "t3a": 1},
               {"t1a": 0.1, "t1b": 0.3, "t2a": 4.0, "t3a": 3.0})
    assert prune_ladder(pts, EX) == ["t1a", "t1b", "t3a"]


def test_cheaper_or_better_tiers_are_kept():
    # accuracy 60/80/90/100%, each cheaper per correct answer than every stronger tier
    cost = {"t1a": 0.1, "t1b": 0.3, "t2a": 1.0, "t3a": 3.0}
    pts = (_pts({"t1a": 1, "t1b": 1, "t2a": 1, "t3a": 1}, cost, n=24)
           + _pts({"t1a": 0, "t1b": 1, "t2a": 1, "t3a": 1}, cost, n=8)
           + _pts({"t1a": 0, "t1b": 0, "t2a": 1, "t3a": 1}, cost, n=4)
           + _pts({"t1a": 0, "t1b": 0, "t2a": 0, "t3a": 1}, cost, n=4))
    assert prune_ladder(pts, EX) == EX


def test_too_little_train_data_keeps_full_ladder():
    pts = _pts({"t1a": 1, "t1b": 1, "t2a": 0, "t3a": 1},
               {"t1a": 0.1, "t1b": 0.3, "t2a": 4.0, "t3a": 3.0}, n=5)
    assert prune_ladder(pts, EX) == EX


def test_strongest_is_never_dropped():
    pts = _pts({"t1a": 1, "t1b": 1, "t2a": 1, "t3a": 0},
               {"t1a": 0.1, "t1b": 0.1, "t2a": 0.1, "t3a": 9.0})
    assert prune_ladder(pts, EX)[-1] == "t3a"


def test_dominated_per_correct_answer_even_if_slightly_cheaper():
    # mid tier: 70% at 3.32 (4.74 per correct) vs strongest 100% at 3.43 -> pruned
    pts = (_pts({"t1a": 1, "t1b": 1, "t2a": 1, "t3a": 1},
                {"t1a": 0.1, "t1b": 0.3, "t2a": 3.32, "t3a": 3.43}, n=28)
           + _pts({"t1a": 1, "t1b": 1, "t2a": 0, "t3a": 1},
                  {"t1a": 0.1, "t1b": 0.3, "t2a": 3.32, "t3a": 3.43}, n=12))
    assert prune_ladder(pts, EX) == ["t1a", "t1b", "t3a"]


def test_symmetric_flag_drops_a_rung_dominated_by_an_earlier_one():
    """D-131: price order put t1b before t1a on the hard suite, and t1b was both more accurate
    and cheaper; the D-085 rule (later executors only) kept t1a, the symmetric flag drops it."""
    ex = ["t1b", "t1a", "t3a"]
    pts = (_pts({"t1b": 1, "t1a": 0, "t3a": 1}, {"t1b": 0.3, "t1a": 1.3, "t3a": 8.0}, n=30)
           + _pts({"t1b": 1, "t1a": 1, "t3a": 0}, {"t1b": 0.3, "t1a": 1.3, "t3a": 8.0}, n=10)
           + _pts({"t1b": 0, "t1a": 0, "t3a": 1}, {"t1b": 0.3, "t1a": 1.3, "t3a": 8.0}, n=10))
    assert prune_ladder(pts, ex) == ex                      # default: unchanged behaviour
    assert prune_ladder(pts, ex, symmetric=True) == ["t1b", "t3a"]
