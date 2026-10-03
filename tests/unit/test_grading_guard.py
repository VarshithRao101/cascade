"""A hung math parse must never block later grades (pool replaced after a timeout)."""

import threading
import time

from certcascade.evalkit import grading


def test_stuck_calls_do_not_block_later_grades(monkeypatch):
    monkeypatch.setattr(grading, "MATH_TIMEOUT_S", 0.2)
    release = threading.Event()
    before = grading.TIMEOUTS["count"]
    for _ in range(3):  # more stuck calls than the pool has threads
        assert grading.guarded(lambda: release.wait(5), "timeout") == "timeout"
    t0 = time.perf_counter()
    assert grading.guarded(lambda: "ok", None) == "ok"
    assert time.perf_counter() - t0 < 0.2
    assert grading.TIMEOUTS["count"] - before == 3
    release.set()


def test_math_grading_still_works():
    ok, got = grading.grade_math_expr("so the answer is $\\frac{1}{2}$", "0.5")
    assert ok
