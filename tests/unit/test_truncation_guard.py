from certcascade.core.types import ExecResult, ExecTask, Message
from certcascade.pipeline.execution import MAX_CONTINUATIONS, execute_with_guard, stitch


def test_stitch_removes_repeated_tail():
    prev = "Step 1: compute the derivative of the function"
    new = "derivative of the function and then simplify."
    assert stitch(prev, new) == "Step 1: compute the derivative of the function and then simplify."


def test_stitch_keeps_short_coincidences():
    assert stitch("I like the ", "the cat") == "I like the the cat"  # < MIN_OVERLAP


class AlwaysLength:
    id = "x"

    def __init__(self):
        self.calls = []

    def fingerprint(self):
        return "fp"

    def run(self, task):
        self.calls.append(task)
        return ExecResult(executor_id="x", text="abc ", tokens_out=5, finish_reason="length")


def test_guard_bounded_and_reports_exhaustion():
    ex = AlwaysLength()
    res, rounds = execute_with_guard(ex, ExecTask(query_id="q", messages=[
        Message(role="user", content="hi")], max_tokens=7))
    assert len(rounds) == MAX_CONTINUATIONS + 1 and res.finish_reason == "length"
    assert res.tokens_out == 5 * len(rounds)
    # continuation prompts carry the partial answer and keep the per-round token cap
    last = ex.calls[-1]
    assert last.messages[-2].role == "assistant" and last.max_tokens == 7
