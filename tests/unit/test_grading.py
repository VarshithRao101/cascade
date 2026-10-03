import os
from pathlib import Path

import pytest

from certcascade.evalkit.datasets import Item, load_items
from certcascade.evalkit.grading import (
    extract_mc,
    grade,
    grade_math_expr,
    grade_mc,
    grade_numeric,
)
from certcascade.executors.sandbox import run_python


@pytest.mark.parametrize("text,gold,ok", [
    ("She makes 9 * 2 = $18 a day.\n#### 18", "18", True),
    ("The answer is 1,234.", "1234", True),
    ("so 3.5 hours", "3.5", True),
    ("first 5 then 7", "5", False),
    ("no number here", "5", False),
])
def test_numeric(text, gold, ok):
    assert grade_numeric(text, gold)[0] is ok


@pytest.mark.parametrize("text,gold,ok", [
    (r"Therefore $\boxed{\frac{1}{2}}$.", r"\frac{1}{2}", True),
    (r"$\boxed{0.5}$", r"\frac{1}{2}", True),
    (r"$\boxed{(3, \pi/2)}$", r"\left( 3, \frac{\pi}{2} \right)", True),
    (r"$\boxed{0.6}$", r"\frac{1}{2}", False),
])
def test_math_expr(text, gold, ok):
    assert grade_math_expr(text, gold)[0] is ok


@pytest.mark.parametrize("text,expect", [
    ("The answer is (C).", "C"), ("Answer: **J**", "J"), ("B. because ...", "B"),
    ("I think it's D", "D"), ("none", None),
])
def test_extract_mc(text, expect):
    assert extract_mc(text) == expect


def test_mc_grade():
    assert grade_mc("Answer: c", "C")[0] and not grade_mc("Answer: A", "C")[0]


def test_sandbox_pass_fail_timeout():
    assert run_python("print(1+1)").stdout.strip() == "2"
    assert not run_python("raise SystemExit(3)").ok
    r = run_python("while True: pass", timeout_s=1.5)
    assert r.timed_out and not r.ok


def test_sandbox_env_has_no_secrets(monkeypatch):
    monkeypatch.setenv("CASCADE_AGGREGATOR_KEY", "sk-should-not-leak")
    out = run_python("import os; print(sorted(os.environ))").stdout
    assert "CASCADE_AGGREGATOR_KEY" not in out and "sk-should" not in out


def test_code_grading_toy():
    item = Item(id="t", dataset="mbppplus", task_type="code", grading="code_tests",
                question="add", answer="", tests="assert add(2, 3) == 5\n", entry_point="add")
    good = "Here:\n```python\ndef add(a, b):\n    return a + b\n```"
    bad = "```python\ndef add(a, b):\n    return a - b\n```"
    assert grade(item, good) == (True, "pass")
    assert grade(item, bad) == (False, "fail")


RAW = Path("data/raw")


@pytest.mark.skipif(not (RAW / "humanevalplus.jsonl").exists(), reason="datasets not pulled")
@pytest.mark.parametrize("name", ["humanevalplus", "mbppplus", "gsm8k", "math500", "mmlu_pro"])
def test_gold_answers_grade_correct(name):
    """Sanity: each dataset's own reference answer must grade as correct (first 15 items)."""
    if name in ("humanevalplus", "mbppplus") and os.environ.get("CASCADE_SKIP_SLOW"):
        pytest.skip("slow")
    items = load_items(name)[:15]
    for it in items:
        ref = it.answer
        if it.grading == "math_expr":
            ref = f"$\\boxed{{{it.answer}}}$"
        if it.grading == "mc":
            ref = f"The answer is ({it.answer})."
        if it.grading == "code_tests":
            ref = f"```python\n{it.answer}\n```"
        ok, got = grade(it, ref)
        assert ok, f"{it.id}: gold did not grade correct (extracted {got!r})"


def test_bare_latex_answers_are_parsed():
    # real minimax-m3 output (2026-10-03): bare LaTeX, no $...$ or \boxed
    from certcascade.evalkit.grading import grade_math_expr

    assert grade_math_expr("\\sqrt{117}", "3\\sqrt{13}")[0]
    assert grade_math_expr("Answer: \\frac{1}{2}.", "0.5")[0]
    assert not grade_math_expr("\\sqrt{116}", "3\\sqrt{13}")[0]
