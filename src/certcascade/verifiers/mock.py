"""Mock verifier with a known blind spot β (false_accept) and false-reject rate φ.

Used to exercise N1 machinery offline: on a wrong answer it passes with probability β,
on a correct one it fails with probability φ. Seeded per (query, verifier, answer).
"""

from __future__ import annotations

import random

from certcascade.core.ids import sha
from certcascade.core.types import ExecResult, ExecTask, VerifierResult
from certcascade.executors.mock import WRONG_SUFFIX


def mock_is_correct(text: str, gold: str) -> bool:
    return text.strip() == gold.strip() and not text.endswith(WRONG_SUFFIX)


class MockVerifier:
    def __init__(self, verifier_id: str, false_accept: float, false_reject: float) -> None:
        self.id = verifier_id
        self.false_accept = false_accept
        self.false_reject = false_reject

    def verify(self, task: ExecTask, result: ExecResult) -> VerifierResult:
        gold = str(task.meta.get("answer", "ok"))
        correct = mock_is_correct(result.text, gold)
        rng = random.Random(int(sha(f"{task.query_id}|{self.id}|{result.text}"), 16))
        passed = (rng.random() >= self.false_reject) if correct else (
            rng.random() < self.false_accept
        )
        return VerifierResult(
            verifier_id=self.id,
            passed=passed,
            latency_ms=5.0,
            evidence={"mock": True, "truly_correct": correct},
        )
