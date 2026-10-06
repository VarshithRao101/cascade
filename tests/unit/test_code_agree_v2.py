from certcascade.verifiers.code_agree import code_agree, probe_calls

Q = '''def add_n(xs, n):
    """Add n to every element.
    >>> add_n([1, 2], 3)
    [4, 5]
    >>> add_n([0], 1)
    [1]
    """
'''
GOOD = "```python\ndef add_n(xs, n):\n    return [x + n for x in xs]\n```"
BAD = "```python\ndef add_n(xs, n):\n    return [x + n for x in xs[:2]]\n```"  # wrong on long lists
STRICT_INPUT = ("```python\ndef add_n(xs, n):\n    assert xs, 'empty'\n"
                "    return [x + n for x in xs]\n```")


def test_round_robin_and_pair_mutants():
    calls = probe_calls(Q)
    assert calls[:2] == ["add_n([1, 2], 3)", "add_n([0], 1)"]
    assert len(calls) <= 48
    assert any(c.endswith(", 1)") for c in calls[2:6])  # second example mutated early
    assert "add_n([], 4)" in calls  # both arguments mutated together


def test_longer_list_mutant_exposes_truncation_bug():
    assert code_agree(Q, GOOD, BAD) is False


def test_lenient_ignores_one_sided_exception_on_a_mutant():
    assert code_agree(Q, GOOD, STRICT_INPUT, lenient=True) is True  # differs only on add_n([], ..)
    assert code_agree(Q, GOOD, STRICT_INPUT, lenient=False) is False


def test_lenient_still_requires_the_prompt_examples_to_match():
    wrong_on_example = "```python\ndef add_n(xs, n):\n    return [x - n for x in xs]\n```"
    assert code_agree(Q, GOOD, wrong_on_example, lenient=True) is False


def test_results_compare_like_python_equality():
    from certcascade.verifiers.code_agree import same_result
    assert same_result("{40: 2, 10: 4}", "{10: 4, 40: 2}")  # dict order
    assert same_result("(1.0, 0.0)", "(1, 0.0)")  # 1 == 1.0
    assert same_result("0.30000000000000004", "0.3")  # float noise
    assert not same_result("[18, 12]", "{18, 12}")  # list vs set: a real difference
    assert not same_result("[1, 2]", "(1, 2)")  # list vs tuple fails a == assert
    assert not same_result("EXC:ValueError", "0")
