"""Deterministic offline executor for tests and P0 smoke runs (zero cost, no network).

Correctness is simulated from ground truth carried in task.meta:
  meta["answer"]     gold answer string
  meta["difficulty"] true difficulty in [0,10] (eval-only; never used for routing)
P(correct) = clip(skill - difficulty_slope * difficulty, 0, 1), drawn from a RNG seeded by
(query_id, model name), so results are reproducible and change when the model version
changes, which is how later N5 tests simulate a model swap.
"""

from __future__ import annotations

import random

from certcascade.config.schema import MockParams
from certcascade.core.ids import sha
from certcascade.core.types import ExecResult, ExecTask

WRONG_SUFFIX = " [mock-wrong]"


def approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _rng(*parts: str) -> random.Random:
    return random.Random(int(sha("|".join(parts), 16), 16))


class MockExecutor:
    def __init__(self, executor_id: str, model: str, params: MockParams) -> None:
        self.id = executor_id
        self.model = model
        self.params = params

    def fingerprint(self) -> str:
        return sha(f"{self.model}|{self.params.model_dump_json()}")

    def p_correct(self, difficulty: float) -> float:
        p = self.params.skill - self.params.difficulty_slope * difficulty
        return min(1.0, max(0.0, p))

    def run(self, task: ExecTask) -> ExecResult:
        gold = str(task.meta.get("answer", "ok"))
        difficulty = float(task.meta.get("difficulty", 0.0))
        rng = _rng(task.query_id, self.model)
        correct = rng.random() < self.p_correct(difficulty)
        full = gold if correct else gold + WRONG_SUFFIX

        continuation = bool(task.meta.get("continuation", False))
        truncated = (not continuation) and rng.random() < self.params.truncate_rate
        if truncated:
            text, finish = full[: max(1, len(full) // 2)], "length"
        elif continuation:
            done = int(task.meta.get("continuation_done", 0))
            text, finish = full[done:], "stop"
        else:
            text, finish = full, "stop"

        tokens_in = sum(approx_tokens(m.content) for m in task.messages)
        tokens_out = self.params.out_tokens // (2 if truncated else 1)
        return ExecResult(
            executor_id=self.id,
            text=text,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=self.params.latency_ms,
            finish_reason=finish,
            model_fingerprint=self.fingerprint(),
            provenance={"model": self.model, "mock": True, "correct": correct},
        )
