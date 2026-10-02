"""P5 part 5.4: break-even gates (they may only send traffic to the strongest executor)."""

import pytest

from certcascade.calibration.fit import CalPoint
from certcascade.router.breakeven import BreakEven, FamilyStats, cheap_features, fit_breakeven
from certcascade.router.policy import TaskPolicy

TP = TaskPolicy("f", ["s", "m", "l"], [3.0, 6.0], margin=False, verify=True,
                pairing={"s": "v", "m": "v"}, max_escalations=2)


def test_path_cost_recursion():
    be = BreakEven(families={"f": FamilyStats({"s": 1, "m": 5, "l": 20},
                                              {"s": 0.5, "m": 0.5}, {"s": 2, "m": 2})})
    # E(m) = 5 + 2 + 0.5*20 = 17 ; E(s) = 1 + 2 + 0.5*E(m) = 11.5
    assert be.path_cost(TP, "f", 1) == pytest.approx(17)
    assert be.path_cost(TP, "f", 0) == pytest.approx(11.5)
    assert be.s3b_strongest(TP, "f", 0)[0] is False
    costly = BreakEven(families={"f": FamilyStats({"s": 1, "m": 5, "l": 20},
                                                  {"s": 0.05, "m": 0.05}, {"s": 9, "m": 9})})
    go, e, strong = costly.s3b_strongest(TP, "f", 0)
    assert go and e > strong == 20


def test_s3a_fit_learns_negative_savings_for_hard_looking_queries():
    pts, texts = [], {}
    for i in range(200):
        hard = i % 2 == 0
        pid = f"p{i}"
        texts[pid] = ("```python\ndef f():\n    return 1\n```\n" * 3) if hard else "hi there?"
        # hard items fail every check: s -> m -> l (costlier than going straight to l)
        pts.append(CalPoint(pid, "t", 0.0, 0.0, {"s": int(not hard), "m": int(not hard),
                                                 "l": 1}, {"s": 1.0, "m": 5.0, "l": 10.0},
                            {"s": {"v": int(not hard)}, "m": {"v": int(not hard)}},
                            {"s": {"v": 3.0}, "m": {"v": 3.0}}))
    be = fit_breakeven(pts, pts, texts, {"t": TP}, {"t": "f"}, overhead_usd=0.0)
    assert be.s3a_bypass(texts["p0"])[0] and not be.s3a_bypass(texts["p1"])[0]
    assert be.families["f"].vpass["s"] == pytest.approx(0.5)
    rt = BreakEven.from_meta(be.to_meta())
    assert rt.s3a_coef == be.s3a_coef and len(cheap_features("x")) == len(be.s3a_coef)
