import pytest

from certcascade.evalkit.baselines import Row, _ci, evaluate, pick_threshold


def _rows() -> list[Row]:
    # 10 items: strong always right; weak right on the first 7 (the "easy" ones)
    out = []
    for i in range(10):
        out.append(Row(item_id=f"i{i}", dataset="d", correct={"S": 1, "W": int(i < 7)},
                       cost={"S": 0.01, "W": 0.001}, latency={"S": 100, "W": 10},
                       tokens={"S": (10, 20), "W": (10, 20)}))
    return out


def test_evaluate_single_model():
    rows = _rows()
    a = evaluate(rows, {r.item_id: "S" for r in rows}, "A", strong="S")
    w = evaluate(rows, {r.item_id: "W" for r in rows}, "A0", strong="S")
    assert a.acc == 1.0 and a.usd_per_1k == pytest.approx(10.0) and a.strong_share == 1.0
    assert w.acc == 0.7 and w.usd_per_1k == pytest.approx(1.0)


def test_threshold_picks_cheapest_feasible():
    rows = _rows()
    # a perfect router score: hard items (7,8,9) score high
    scores = {f"i{i}": (0.9 if i >= 7 else 0.1 + i / 100) for i in range(10)}
    tau = pick_threshold(rows, scores, "S", "W", max_acc_drop=0.0)
    choice = {r.item_id: ("S" if scores[r.item_id] >= tau else "W") for r in rows}
    res = evaluate(rows, choice, "B", strong="S")
    assert res.acc == 1.0 and res.strong_share == pytest.approx(0.3)


def test_bootstrap_ci_contains_mean_and_is_deterministic():
    v = [1] * 70 + [0] * 30
    lo, hi = _ci(v)
    assert lo < 0.7 < hi and (lo, hi) == _ci(v)


def test_table_is_windows_console_safe():
    """Regression: the baselines table must encode in cp1252 (Windows console)."""
    from certcascade.evalkit.baselines import format_table

    rows = _rows()
    r = evaluate(rows, {x.item_id: "S" for x in rows}, "A", strong="S", note="tau=0.5")
    format_table([r], "validation").encode("cp1252")
