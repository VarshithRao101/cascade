"""Shared execution with the truncation guard (docs/06 S6). Used by the pipeline and by
label collection, so labels are produced exactly the way production answers are."""

from __future__ import annotations

from certcascade.core.interfaces import Executor
from certcascade.core.types import ExecResult, ExecTask, Message

MAX_CONTINUATIONS = 3
CONTINUE_PROMPT = (
    "Continue exactly where you stopped. Do not repeat anything already written, "
    "do not add a preamble."
)


def execute_with_guard(ex: Executor, task: ExecTask,
                       max_continuations: int = MAX_CONTINUATIONS
                       ) -> tuple[ExecResult, list[ExecResult]]:
    """Run once; while finish_reason == 'length', ask to continue and stitch.
    Returns (stitched result, per-round results). The stitched result keeps the last
    round's finish_reason, so an exhausted guard is visible as 'length'."""
    rounds: list[ExecResult] = []
    text = ""
    for i in range(max_continuations + 1):
        meta = dict(task.meta)
        msgs = task.messages
        if i > 0:
            meta.update(continuation=True, continuation_done=len(text))
            msgs = [*task.messages, Message(role="assistant", content=text),
                    Message(role="user", content=CONTINUE_PROMPT)]
        r = ex.run(task.model_copy(update={"meta": meta, "messages": msgs}))
        rounds.append(r)
        text += r.text
        if r.finish_reason != "length":
            break
    last = rounds[-1]
    stitched = last.model_copy(update={
        "text": text,
        "tokens_in": sum(r.tokens_in for r in rounds),
        "tokens_out": sum(r.tokens_out for r in rounds),
        "cached_tokens": sum(r.cached_tokens for r in rounds),
        "latency_ms": sum(r.latency_ms for r in rounds),
    })
    return stitched, rounds
