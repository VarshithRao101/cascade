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

WRONG_TEXT = "mock-wrong-answer"
# Answering shorter than the question needs (by 0..3 classes) multiplies P(correct) by:
LENGTH_PENALTY = (1.0, 0.55, 0.25, 0.10)
# Output tokens relative to `out_tokens` for each requested length class.
LENGTH_TOKENS = {"L0": 0.15, "L1": 0.5, "L2": 1.0, "L3": 2.2}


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

    def p_correct(self, difficulty: float, shortfall: int = 0) -> float:
        p = self.params.skill - self.params.difficulty_slope * difficulty
        p *= LENGTH_PENALTY[min(max(shortfall, 0), 3)]
        return min(1.0, max(0.0, p))

    def run(self, task: ExecTask) -> ExecResult:
        gold = str(task.meta.get("answer", "ok"))
        difficulty = float(task.meta.get("difficulty", 0.0))
        lc = task.meta.get("length_class")
        shortfall = int(task.meta.get("needed_length", 0)) - int(str(lc)[1]) if lc else 0
        rng = _rng(task.query_id, self.model)
        # One uniform draw per (query, model): correctness is monotone in the length class.
        correct = rng.random() < self.p_correct(difficulty, shortfall)
        full = gold if correct else WRONG_TEXT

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
        scale = LENGTH_TOKENS.get(str(lc), 1.0) if lc else 1.0
        tokens_out = max(1, int(self.params.out_tokens * scale) // (2 if truncated else 1))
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
