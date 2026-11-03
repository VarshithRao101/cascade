"""Shared helpers for verifiers: the question text and final-answer agreement.

`answers_agree` compares two model answers to the SAME question (no gold involved):
  math     boxed answers -> Math-Verify equivalence; otherwise the extracted final numbers
  factual  multiple-choice letters (when both answers contain one)
  other    not applicable (None)
"""

from __future__ import annotations

from certcascade.core.types import ExecTask
from certcascade.evalkit.grading import (
    _to_float,
    extract_mc,
    extract_numeric,
    isolated,
)


def question_of(task: ExecTask) -> str:
    for m in reversed(task.messages):
        if m.role == "user":
            return m.content
    return task.messages[-1].content


def _math_equal_work(a: str, b: str) -> bool:
    """Runs in a worker process (top level, so it can be pickled)."""
    from math_verify import verify

    from certcascade.evalkit.grading import parse_answer

    pa, pb = parse_answer(a), parse_answer(b)
    return bool(pa and pb and verify(pa, pb, timeout_seconds=None))


def _math_equal(a: str, b: str) -> bool:
    return isolated(_math_equal_work, (a, b), False)  # killable: SymPy can run for minutes


def _pair(xa, xb, a: str, b: str):
    """Both extracted -> compare later; exactly one -> disagree; none -> same text or n/a."""
    if xa is None and xb is None:
        return True if a.strip() and a.strip() == b.strip() else None
    if xa is None or xb is None:
        return False
    return "cmp"


def answers_agree(task_type: str, a: str, b: str, question: str | None = None) -> bool | None:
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
    if task_type == "code" and question:
        from certcascade.verifiers.code_agree import code_agree

        return code_agree(question, a, b)  # differential testing (D-082)
    return None
