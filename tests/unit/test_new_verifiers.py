"""D-082: code agreement by differential testing and the composite `all` verifier."""

from certcascade.core.types import ExecResult, ExecTask, Message, VerifierResult
from certcascade.verifiers.answers import answers_agree
from certcascade.verifiers.code_agree import code_agree, probe_calls
from certcascade.verifiers.composite import AllVerifier, combine

Q = '''def add(a: int, b: int) -> int:
    """Add two numbers.
    >>> add(2, 3)
    5
    >>> add(-1, 1)
    0
    """
'''
GOOD = "```python\ndef add(a, b):\n    return a + b\n```"
GOOD2 = "```python\ndef add(a, b):\n    return b + a\n```"
OVERFIT = ("```python\ndef add(a, b):\n    if a == 2: return 5\n    if a == -1: return 0\n"
           "    return a * b\n```")


def test_probe_calls_include_examples_and_mutants():
    calls = probe_calls(Q)
    assert calls[:2] == ["add(2, 3)", "add(-1, 1)"] and len(calls) > 2


def test_equivalent_programs_agree():
    assert code_agree(Q, GOOD, GOOD2) is True


def test_overfitted_program_is_exposed_by_mutants():
    """Passes both visible examples, but differs on mutated inputs."""
    assert code_agree(Q, GOOD, OVERFIT) is False


def test_no_example_calls_is_not_applicable():
    assert code_agree("Write a function that adds.", GOOD, GOOD2) is None


def test_answers_agree_routes_code_with_question():
    assert answers_agree("code", GOOD, GOOD2, Q) is True
    assert answers_agree("code", GOOD, GOOD2) is None  # no question: cannot test


class _V:
    def __init__(self, vid, passed, applicable=True, cost=0.1):
        self.id, self.p, self.a, self.c, self.calls = vid, passed, applicable, cost, 0

    def verify(self, task, result):
        self.calls += 1
        return VerifierResult(verifier_id=self.id, passed=self.p, applicable=self.a,
                              cost_usd=self.c)


def _run(v):
    return v.verify(ExecTask(query_id="q", messages=[Message(role="user", content="x")]),
                    ExecResult(executor_id="e", text="y"))


def test_all_passes_only_when_every_member_passes():
    a, b = _V("a", True), _V("b", True)
    r = _run(AllVerifier("ab", [a, b]))
    assert r.passed and r.applicable and abs(r.cost_usd - 0.2) < 1e-9


def test_all_stops_at_first_failure_and_na_is_na():
    a, b = _V("a", False), _V("b", True)
    r = _run(AllVerifier("ab", [a, b]))
    assert not r.passed and b.calls == 0  # second member never paid for
    r = _run(AllVerifier("ab", [_V("a", True), _V("b", False, applicable=False)]))
    assert not r.passed and not r.applicable


def test_combine_from_stored_rows():
    assert combine([(1, 1, 0.1), (1, 1, 0.2)]) == (1, 1, 0.30000000000000004)
    assert combine([(1, 1, 0.1), (1, 0, 0.2)])[:2] == (1, 0)
    assert combine([(1, 1, 0.1), (0, 0, 0.0)])[:2] == (0, 0)


def test_code_agreement_pays_partner_only_when_testable():
    """No example calls in the prompt -> not applicable without a paid partner call."""
    from tests.unit.test_verifiers import FakePricer, Fixed, res, task

    from certcascade.verifiers.agreement import AgreementVerifier

    partner = Fixed("p", GOOD2)
    v = AgreementVerifier("agree", partner, FakePricer())
    assert not v.verify(task("write adder", task_type="code"), res(GOOD)).applicable
    assert partner.calls == 0
    r = v.verify(task(Q, task_type="code"), res(GOOD))
    assert r.applicable and r.passed and partner.calls == 1
