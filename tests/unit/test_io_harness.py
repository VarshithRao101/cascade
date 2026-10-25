"""D-120 contest problems: stdin/stdout harness, grader, verifiers and normalizers."""

import json

from certcascade.evalkit import io_harness
from certcascade.evalkit.datasets import Item, _codecontests, _supergpqa
from certcascade.evalkit.grading import grade
from certcascade.executors.sandbox import run_python
from certcascade.verifiers.code_agree import code_agree

SUM = "```python\na, b = map(int, input().split())\nprint(a + b)\n```"
SUM_FAST = "```python\nimport sys\na, b = map(int, open(0).read().split())\nprint(a+b)\n```"
WRONG = "```python\na, b = map(int, input().split())\nprint(a - b)\n```"
CRASH = "```python\nraise ValueError('x')\n```"
CASES = [("1 2\n", "3\n"), ("10 5\n", "15\n"), ("-1 1\n", "0\n")]


def _item() -> Item:
    q = "Add two numbers.\nVisible examples:\n" + io_harness.format_examples(CASES[:1])
    return Item(id="cc-x", dataset="codecontests", task_type="code", grading="code_io",
                question=q, answer="", tests=json.dumps(CASES), meta={"time_limit": 1})


def test_examples_round_trip():
    q = io_harness.format_examples(CASES[:2])
    assert io_harness.examples(q) == CASES[:2]


def test_same_output_is_token_wise_with_float_tolerance():
    assert io_harness.same_output("3 \n", "3\n")
    assert io_harness.same_output("0.3333333", "0.33333331")
    assert not io_harness.same_output("3", "4")
    assert not io_harness.same_output("EXC:ValueError", "3")


def test_grader_accepts_correct_and_rejects_wrong_or_crashing():
    it = _item()
    assert grade(it, SUM)[0]
    assert grade(it, SUM_FAST)[0]  # open(0) idiom reads the case input
    assert not grade(it, WRONG)[0]
    assert not grade(it, CRASH)[0]


def test_run_cases_isolates_cases():
    ok, outs = io_harness.run_cases("print(input())", [("a\n", "a\n"), ("b\n", "b\n")], 20,
                                    run_python)
    assert ok and outs == ["a\n", "b\n"]


def test_io_agreement_on_visible_examples():
    q = _item().question
    assert code_agree(q, SUM, SUM_FAST) is True
    assert code_agree(q, SUM, WRONG) is False


def test_codecontests_normalizer_keeps_python3_problems_only():
    t = {"input": ["1 2\n"], "output": ["3\n"]}
    row = {"name": "1_A. Sum", "description": "Add.", "public_tests": t,
           "private_tests": {"input": ["2 2\n", "3 3\n"], "output": ["4\n", "6\n"]},
           "generated_tests": {"input": [], "output": []},
           "solutions": {"language": [2, 3],
                         "solution": ["cpp", "print(sum(map(int,input().split())))"]},
           "input_file": "", "output_file": "", "cf_rating": 1500,
           "time_limit": {"seconds": 1, "nanos": 0}}
    no_py = {**row, "name": "1_B. Other", "solutions": {"language": [2], "solution": ["cpp"]}}
    items = _codecontests([row, no_py])
    assert [i.id for i in items] == ["cc-1_A_Sum"]
    assert len(io_harness.load_cases(items[0].tests)) == 3
    assert io_harness.examples(items[0].question) == [("1 2\n", "3\n")]
    assert grade(items[0], "```python\n" + items[0].answer + "\n```")[0]


def test_supergpqa_keeps_hard_only():
    rows = [{"uuid": f"{i:032d}", "question": "Q?", "options": ["x", "y"], "answer_letter": "B",
             "discipline": "Science", "field": "Physics",
             "difficulty": "hard" if i % 2 else "easy"} for i in range(10)]
    items = _supergpqa(rows)
    assert items and all(i.grading == "mc" and i.answer == "B" for i in items)
    assert len(items) <= 5
