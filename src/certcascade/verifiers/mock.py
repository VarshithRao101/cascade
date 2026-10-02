"""Mock verifier with a known blind spot β (false_accept) and false-reject rate φ.

Used to exercise N1 machinery offline: on a wrong answer it passes with probability β,
on a correct one it fails with probability φ. Seeded per (query, verifier, answer).
β can depend on the GENERATOR (false_accept_by_executor: tier-conditional blind spots, as
"Cheap Verifiers" reports) and on the SYNTHETIC item difficulty (difficulty_corr: hard
items are both more often wrong and more often missed, i.e. correlated errors):
    β_eff = clip(β_e * (1 + difficulty_corr * (d/5 - 1)), 0, 1),  d in [0, 10].
Everything here is synthetic; nothing measured on mocks is a research result.
"""

from __future__ import annotations

import random

from certcascade.core.ids import sha
from certcascade.core.types import ExecResult, ExecTask, VerifierResult


def mock_is_correct(text: str, gold: str) -> bool:
    return text.strip() == gold.strip()


class MockVerifier:
    def __init__(self, verifier_id: str, false_accept: float, false_reject: float,
                 by_executor: dict[str, float] | None = None,
                 difficulty_corr: float = 0.0) -> None:
        self.id = verifier_id
        self.false_accept = false_accept
        self.false_reject = false_reject
        self.by_executor = dict(by_executor or {})
        self.difficulty_corr = difficulty_corr

    def beta(self, executor_id: str, difficulty: float) -> float:
        b = self.by_executor.get(executor_id, self.false_accept)
        b *= 1.0 + self.difficulty_corr * (difficulty / 5.0 - 1.0)
        return min(1.0, max(0.0, b))

    def verify(self, task: ExecTask, result: ExecResult) -> VerifierResult:
        gold = str(task.meta.get("answer", "ok"))
        correct = mock_is_correct(result.text, gold)
        rng = random.Random(int(sha(f"{task.query_id}|{self.id}|{result.text}"), 16))
        beta = self.beta(result.executor_id, float(task.meta.get("difficulty", 5.0)))
        passed = (rng.random() >= self.false_reject) if correct else (rng.random() < beta)
        return VerifierResult(
            verifier_id=self.id,
            passed=passed,
            latency_ms=5.0,
            evidence={"mock": True, "truly_correct": correct, "beta_eff": round(beta, 4)},
        )
