"""Shared helpers for verifiers: the question text and final-answer agreement.

`answers_agree` compares two model answers to the SAME question (no gold involved):
  math     boxed answers -> Math-Verify equivalence; otherwise the extracted final numbers
  factual  multiple-choice letters (when both answers contain one)
  other    not applicable (None)
"""

from __future__ import annotations

import concurrent.futures as cf

from certcascade.core.types import ExecTask
from certcascade.evalkit.grading import (
    _POOL,
    MATH_TIMEOUT_S,
    _to_float,
    extract_mc,
    extract_numeric,
)


def question_of(task: ExecTask) -> str:
    for m in reversed(task.messages):
        if m.role == "user":
            return m.content
    return task.messages[-1].content


def _math_equal(a: str, b: str) -> bool:
    from math_verify import verify

    from certcascade.evalkit.grading import parse_answer

    def work() -> bool:
        pa, pb = parse_answer(a), parse_answer(b)
        return bool(pa and pb and verify(pa, pb, timeout_seconds=None))

    try:
        return _POOL.submit(work).result(timeout=MATH_TIMEOUT_S)
    except cf.TimeoutError:
        return False


def _pair(xa, xb, a: str, b: str):
    """Both extracted -> compare later; exactly one -> disagree; none -> same text or n/a."""
    if xa is None and xb is None:
        return True if a.strip() and a.strip() == b.strip() else None
    if xa is None or xb is None:
        return False
    return "cmp"


def answers_agree(task_type: str, a: str, b: str) -> bool | None:
    if task_type == "math":
        if "boxed" in a and "boxed" in b:
            return _math_equal(a, b)
        na, nb = extract_numeric(a), extract_numeric(b)
        r = _pair(na, nb, a, b)
        if r != "cmp":
            return r
        fa, fb = _to_float(na), _to_float(nb)
        return fa is not None and fb is not None and abs(fa - fb) < 1e-6
    if task_type == "factual":
        la, lb = extract_mc(a), extract_mc(b)
        r = _pair(la, lb, a, b)
        return (la == lb) if r == "cmp" else r
    return None
