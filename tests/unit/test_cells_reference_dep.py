"""D-121: every cell depends on the reference (strongest) executor, because G-rel loss is
measured against it; a cheap cell that never escalates must still be revoked when it changes."""

from certcascade.calibration.cells import build_cells
from certcascade.calibration.fit import CalPoint
from certcascade.router.policy import CalibratedPolicy, TaskPolicy


def test_cheap_cell_without_escalation_depends_on_reference():
    tp = TaskPolicy("math", ["t1", "t3"], [5.0], margin=False, certified=True,
                    epsilon=0.05, delta=0.05)
    pol = CalibratedPolicy({"math": tp}, "est-1", "cal-1", meta={})
    pts = [CalPoint(f"i{i}", "math", score=float(i % 10), uncertainty=0.0,
                    correct={"t1": 1, "t3": 1}, cost={"t1": 0.001, "t3": 0.01})
           for i in range(20)]
    cells = build_cells(pol, pts, {"t1": "fp1", "t3": "fp3", "t3@meta": "m3"})
    cheap = next(c for c in cells if c.key.executor_id == "t1")
    assert cheap.deps["t1"] == "fp1"
    assert cheap.deps["t3"] == "fp3"  # reference dependency although t1 never escalates
    assert cheap.deps["t3@meta"] == "m3"
