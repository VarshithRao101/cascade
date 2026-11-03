"""D-129: answer comparisons run in killable worker processes, so a runaway SymPy call can no
longer starve the process (the hard_B judge run stalled twice on leaked threads)."""

import threading
import time

from certcascade.evalkit import grading
from certcascade.verifiers.answers import answers_agree


def _double(x):
    return 2 * x


def _sleep_then(x, seconds):
    time.sleep(seconds)
    return x


def test_isolated_returns_result_and_kills_runaway_calls(monkeypatch):
    monkeypatch.setattr(grading, "MATH_TIMEOUT_S", 1.0)
    assert grading.isolated(_double, (21,), None) == 42
    before = grading.TIMEOUTS["count"]
    t0 = time.monotonic()
    assert grading.isolated(_sleep_then, ("late", 60), "default") == "default"
    assert time.monotonic() - t0 < 30 and grading.TIMEOUTS["count"] == before + 1
    assert grading.isolated(_double, (5,), None) == 10  # a fresh pool after the kill


def test_call_on_a_killed_pool_is_resubmitted(monkeypatch):
    """Another call's timeout kills the shared pool; an innocent call in flight gets its real
    result (resubmitted), not the default."""
    monkeypatch.setattr(grading, "MATH_TIMEOUT_S", 2.0)
    assert grading.isolated(_double, (1,), None) == 2  # warm the pool
    out = {}
    slow = threading.Thread(target=lambda: out.update(
        slow=grading.isolated(_sleep_then, ("x", 60), "default")))
    slow.start()
    time.sleep(1.0)  # innocent runs 1.0 s .. 2.5 s: in flight when slow is killed at ~2 s
    out["innocent"] = grading.isolated(_sleep_then, ("ok", 1.5), "default")
    slow.join(60)
    assert out == {"slow": "default", "innocent": "ok"}


def test_math_agreement_still_works():
    assert answers_agree("math", r"so \boxed{\frac{1}{2}}", r"\boxed{0.5}") is True
    assert answers_agree("math", r"\boxed{3}", r"\boxed{4}") is False
