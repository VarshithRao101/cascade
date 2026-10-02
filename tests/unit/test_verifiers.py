"""P4 part 4.1: real verifiers (visible tests, SymPy arithmetic, agreement, judge) + mock β."""

import pytest

from certcascade.config.schema import VerifierConfig
from certcascade.core.types import ExecResult, ExecTask, Message
from certcascade.verifiers.agreement import AgreementVerifier
from certcascade.verifiers.answers import answers_agree
from certcascade.verifiers.code_tests import VisibleTestsVerifier, visible_checks
from certcascade.verifiers.judge import JudgeVerifier, parse_verdict
from certcascade.verifiers.mock import MockVerifier
from certcascade.verifiers.sympy_check import ArithmeticVerifier, check_step, steps

HE_PROMPT = '''def add(a: int, b: int) -> int:
    """Add two numbers.
    >>> add(2, 3)
    5
    >>> add(-1, 1)
    0
    """
'''
MBPP_PROMPT = "Write a function to square a number.\nYour code should pass this test:\n" \
              "assert square(3) == 9"


class FakePricer:
    def cost(self, model_id, tin, tout, cached=0):
        return (tin + tout) / 1e6


class Fixed:
    def __init__(self, eid, text, tin=10, tout=5):
        self.id, self.text, self.tin, self.tout = eid, text, tin, tout
        self.calls = 0

    def run(self, task):
        self.calls += 1
        return ExecResult(executor_id=self.id, text=self.text, tokens_in=self.tin,
                          tokens_out=self.tout)

    def fingerprint(self):
        return "fp"


def task(q, **meta):
    return ExecTask(query_id="q1", messages=[Message(role="user", content=q)], meta=meta)


def res(text, ex="e1"):
    return ExecResult(executor_id=ex, text=text)


def test_visible_checks_doctest_and_assert():
    assert visible_checks(HE_PROMPT) == ["assert (add(2, 3)) == (5), 'add(2, 3)'",
                                         "assert (add(-1, 1)) == (0), 'add(-1, 1)'"]
    assert visible_checks(MBPP_PROMPT) == ["assert square(3) == 9"]
    assert visible_checks("no tests here") == []


def test_code_verifier_pass_fail_na():
    v = VisibleTestsVerifier("vt")
    good = v.verify(task(HE_PROMPT), res("```python\ndef add(a, b):\n    return a + b\n```"))
    bad = v.verify(task(HE_PROMPT), res("```python\ndef add(a, b):\n    return a - b\n```"))
    completion = v.verify(task(HE_PROMPT), res("    return a + b\n"))
    na = v.verify(task("Write hello"), res("```python\ndef f():\n    pass\n```"))
    mbpp = v.verify(task(MBPP_PROMPT), res("def square(x):\n    return x * x\n"))
    assert good.passed and good.applicable
    assert not bad.passed and bad.applicable
    assert completion.passed  # completion-style answer: the signature is prepended
    assert not na.applicable and not na.passed
    assert mbpp.passed


def test_sympy_steps_and_rounding():
    text = "She has 12 * 4 = 48 apples, <<48/2=24>> each, total $1,200 + $300 = $1,500."
    assert [s[1] for s in steps(text)] == ["48", "24", "1,500"]
    assert check_step("10 / 3", "3.33") and not check_step("10 / 3", "3")
    assert check_step("3 x 4", "12")
    v = ArithmeticVerifier("ar")
    assert v.verify(task("q"), res(text)).passed
    wrong = v.verify(task("q"), res("So 7 * 8 = 54 and the answer is 54."))
    assert not wrong.passed and wrong.applicable and wrong.evidence["wrong_steps"]
    assert not v.verify(task("q"), res("The answer is 54.")).applicable


@pytest.mark.parametrize("tt,a,b,want", [
    ("math", "so the answer is 42", "Answer: 42.0", True),
    ("math", "answer: 41", "Answer: 42", False),
    ("math", "$\\boxed{\\frac{1}{2}}$", "$\\boxed{0.5}$", True),
    ("math", "no number", "Answer: 4", False),
    ("factual", "Answer: B", "The answer is (B)", True),
    ("factual", "Answer: B", "Answer: C", False),
    ("code", "x", "x", None),
    ("math", "mock-wrong-answer", "mock-wrong-answer", True),
])
def test_answers_agree(tt, a, b, want):
    assert answers_agree(tt, a, b) is want


def test_agreement_verifier_costs_partner_call():
    partner = Fixed("p", "Answer: 7", tin=100, tout=20)
    v = AgreementVerifier("agree", partner, FakePricer())
    r = v.verify(task("2+5?", task_type="math"), res("the answer is 7"))
    assert r.passed and r.applicable and partner.calls == 1
    assert r.cost_usd == pytest.approx(120 / 1e6) and r.tokens_in == 100
    assert not v.verify(task("x", task_type="code"), res("y")).applicable
    assert partner.calls == 1  # not applicable -> no paid call


@pytest.mark.parametrize("text,want", [("PASS", True), (" fail.", False),
                                       ("PASS or FAIL", None), ("maybe", None)])
def test_parse_verdict(text, want):
    assert parse_verdict(text) is want


def test_judge_verifier():
    j = JudgeVerifier("judge", Fixed("judge", "PASS"), FakePricer())
    r = j.verify(task("q"), res("a"))
    assert r.passed and r.cost_usd > 0
    assert not JudgeVerifier("judge", Fixed("judge", "unsure"), FakePricer()).verify(
        task("q"), res("a")).passed


def test_mock_beta_by_executor_and_difficulty():
    v = MockVerifier("m", 0.1, 0.0, {"strong": 0.5}, difficulty_corr=1.0)
    assert v.beta("small", 5.0) == pytest.approx(0.1)
    assert v.beta("strong", 5.0) == pytest.approx(0.5)
    assert v.beta("strong", 10.0) == pytest.approx(1.0) and v.beta("strong", 0.0) == 0.0
    # Empirical β follows the generator: wrong answers from 'strong' pass far more often.
    def rate(ex):
        return sum(v.verify(task("q", answer="gold", difficulty=5.0).model_copy(
            update={"query_id": f"q{i}"}), res("wrong", ex)).passed for i in range(2000)) / 2000
    assert rate("small") == pytest.approx(0.1, abs=0.03)
    assert rate("strong") == pytest.approx(0.5, abs=0.04)


def test_verifier_config_requires_kind_fields():
    with pytest.raises(ValueError):
        VerifierConfig(id="a", kind="agreement")
    with pytest.raises(ValueError):
        VerifierConfig(id="j", kind="judge", provider="x")
    VerifierConfig(id="j", kind="judge", provider="x", model="m")
