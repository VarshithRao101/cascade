"""Agreement verifier (N1, kind `agreement`): a second, independent solve by another
executor (ideally a different model family); pass iff the final answers agree.

Its cost is the partner's full generation, counted as a verifier cost. Misses are
correlated: two models that share a misconception agree on the same wrong answer, which is
exactly the blind spot β that N1 measures per generator tier instead of assuming away.
"""

from __future__ import annotations

import time

from certcascade.core.interfaces import Executor
from certcascade.core.types import ExecResult, ExecTask, VerifierResult
from certcascade.ledger.costs import Pricer
from certcascade.verifiers.answers import answers_agree


class AgreementVerifier:
    def __init__(self, verifier_id: str, partner: Executor, pricer: Pricer,
                 max_tokens: int = 1024) -> None:
        self.id = verifier_id
        self.partner = partner
        self.pricer = pricer
        self.max_tokens = max_tokens

    def verify(self, task: ExecTask, result: ExecResult) -> VerifierResult:
        task_type = str(task.meta.get("task_type", "other"))
        if task_type not in ("math", "factual", "code"):
            return VerifierResult(verifier_id=self.id, passed=False, applicable=False,
                                  evidence={"reason": f"no answer comparison for {task_type}"})
        if task_type == "code":
            from certcascade.verifiers.answers import question_of
            from certcascade.verifiers.code_agree import probe_calls

            if not probe_calls(question_of(task)):  # nothing to run: never pay the partner
                return VerifierResult(verifier_id=self.id, passed=False, applicable=False,
                                      evidence={"reason": "no example calls to compare on"})
        t0 = time.perf_counter()
        second = self.partner.run(task.model_copy(update={
            "query_id": f"{task.query_id}|{self.id}",
            "max_tokens": max(task.max_tokens, self.max_tokens)}))
        cost = self.pricer.cost(self.partner.id, second.tokens_in, second.tokens_out,
                                second.cached_tokens)
        from certcascade.verifiers.answers import question_of

        agree = answers_agree(task_type, result.text, second.text, question_of(task))
        return VerifierResult(
            verifier_id=self.id, passed=bool(agree), applicable=agree is not None,
            cost_usd=cost, tokens_in=second.tokens_in, tokens_out=second.tokens_out,
            latency_ms=(time.perf_counter() - t0) * 1000,
            evidence={"partner": self.partner.id, "agree": agree,
                      "partner_result": second.model_dump()})  # D-089 tie-break may deliver it
