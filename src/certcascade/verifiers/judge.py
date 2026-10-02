"""LLM-judge verifier (N1, kind `judge`). The judge model comes from verifiers.yaml and is
priced under the verifier's id in prices.yaml. It sees the question and the proposed answer
(never the gold answer) and must reply PASS or FAIL. An unparseable reply counts as FAIL.
Known blind spot: judges accept fluent wrong answers, more so for stronger generators.
"""

from __future__ import annotations

import time

from certcascade.core.interfaces import Executor
from certcascade.core.types import ExecResult, ExecTask, Message, VerifierResult
from certcascade.ledger.costs import Pricer
from certcascade.verifiers.answers import question_of

JUDGE_SYSTEM = (
    "You are a strict grader. Decide whether the proposed answer to the question is fully "
    "correct. Check the final answer and any code or calculation it relies on. Reply with "
    "exactly one word: PASS if it is correct, FAIL otherwise."
)


def parse_verdict(text: str) -> bool | None:
    t = text.strip().upper()
    has_pass, has_fail = "PASS" in t, "FAIL" in t
    if has_pass == has_fail:
        return None
    return has_pass


class JudgeVerifier:
    def __init__(self, verifier_id: str, model: Executor, pricer: Pricer,
                 max_tokens: int = 16) -> None:
        self.id = verifier_id
        self.model = model
        self.pricer = pricer
        self.max_tokens = max_tokens

    def verify(self, task: ExecTask, result: ExecResult) -> VerifierResult:
        t0 = time.perf_counter()
        prompt = (f"Question:\n{question_of(task)}\n\nProposed answer:\n{result.text}\n\n"
                  "Verdict (PASS or FAIL):")
        out = self.model.run(ExecTask(
            query_id=f"{task.query_id}|{self.id}", max_tokens=self.max_tokens,
            messages=[Message(role="system", content=JUDGE_SYSTEM),
                      Message(role="user", content=prompt)]))
        verdict = parse_verdict(out.text)
        return VerifierResult(
            verifier_id=self.id, passed=bool(verdict),
            cost_usd=self.pricer.cost(self.id, out.tokens_in, out.tokens_out, out.cached_tokens),
            tokens_in=out.tokens_in, tokens_out=out.tokens_out,
            latency_ms=(time.perf_counter() - t0) * 1000,
            evidence={"verdict": out.text.strip()[:40], "parsed": verdict})
