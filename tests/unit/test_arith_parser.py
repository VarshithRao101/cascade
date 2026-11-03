"""Arithmetic verifier on real model working (2026-10-03 audit of correct answers that the
old parser rejected), plus wrong steps it must still catch."""

import pytest

from certcascade.core.types import ExecResult, ExecTask, Message
from certcascade.verifiers.sympy_check import ArithmeticVerifier, check_step, steps

CORRECT = [
    "10 L, 2/3 water → 10 × 2/3 = 20/3 L water.",
    "8 × $5 + 8 × $3 = $40 + $24 = $64",
    "3 × $68 + 2 × $80 + 6 × $55 = $204 + $160 + $330 = $694",
    r"Bobby has \(3 \times 15 - 5 = 40\) games.",
    "4/20 = 20%",
    "500 + (3 × 500) + (1/4 × 500) = 500 + 1500 + 125 = 2125",
    "Straw used: 3r·6 + 10h·5 + 20 = 160",
    "20 + 30 − 24 − 5 + 17 = 38",
    "(-48 + 21 + (-3))/3 = -30/3 = -10",
    "3 miles × 2 × 5 = 30 miles",
    r"\((20 + 10) \div 5 \times (20 - 12) = 6 \times 8 = 48\)",
    "$10,000 + $800 − ($5,000 + $200) = $5,600",
    "640/3 − 210 = 640/3 − 630/3 = 10/3 ≈ 3.33",
    "12 sessions × ($25 + $1.50×10) = $480.",
    "Chicken: 6 × 2×($10/5) = 6 × $4 = $24.",
    "GSM8K style <<48/2=24>> then 24 + 6 = 30",
    "x = 2 and 3 + 4 = 7",
    "The tree weighed  20 × 400 = 8{,}000  pounds.",
    "Job B: $42,000 - $6,000 = $36,000. 10% of it",
    "4 ÷ 8 × 100 = 50%",
    "Each pack has 8, so  54 ÷ 8 = 6  full packs with 6 leftover",
    "42 ÷ 8 = 5  remainder  2",
    "6432 ÷ 132 = 48 remainder 96",
    "500 + 800 = 1300. 10% of 1300 = 130.",
]
WRONG = [
    ("12 * 4 = 46", "12 * 4"),
    ("8 × $5 + 8 × $3 = $40 + $25 = $65", "8 × $5 + 8 × $3"),
    ("4/20 = 25%", "4/20"),
    ("54 ÷ 8 = 7 full packs", "54 ÷ 8"),
    (r"\(3 \times 15 - 5 = 45\)", "3 × 15 - 5"),
]


def _verify(text: str):
    task = ExecTask(query_id="q", messages=[Message(role="user", content="q")])
    return ArithmeticVerifier("arith").verify(task, ExecResult(executor_id="t", text=text))


@pytest.mark.parametrize("text", CORRECT)
def test_correct_working_is_never_rejected(text):
    r = _verify(text)
    assert r.passed or not r.applicable, (text, r.evidence)


@pytest.mark.parametrize("text,left", WRONG)
def test_wrong_steps_are_caught(text, left):
    r = _verify(text)
    assert r.applicable and not r.passed, (text, r.evidence)


def test_chained_right_side_is_read_whole():
    assert ("10 × 2/3", "20/3") in steps("10 × 2/3 = 20/3 L")
    assert check_step("10 × 2/3", "20/3") is True


def test_huge_powers_are_skipped_not_computed():
    """D-129: an exact 2^(10^9) froze a hard_B verifier run (huge integer, GIL held)."""
    import time

    t0 = time.monotonic()
    assert check_step("2^(10^9)", "5") is None  # too large to check: not applicable
    assert check_step("2012^(2012^(2013))", "5") is None  # a tower (froze evalf, found live)
    assert check_step("(2012^(2012))^(2012^(2012))", "5") is None
    assert check_step("(-14)(-1) - 0^2", "14") is None  # implicit product: not readable
    assert check_step("8(251^3+251^3)", "5") is None
    assert time.monotonic() - t0 < 2
    assert check_step("2^10", "1024") is True and check_step("2^10", "1000") is False
    assert check_step("3^4 + 2", "83") is True and check_step("(1/3)^2", "0.11") is True
