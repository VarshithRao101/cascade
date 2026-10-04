"""Composite verifier `all` (D-082): passes only if EVERY member verifier passes.

A stricter check trades more false rejects (extra escalations) for fewer false accepts
(silent failures). N1 measures its beta/phi per (family, executor) like any other verifier
and pairs it only where that trade certifies more cheaply. Members run in order and the
check stops at the first failing member (no cost for the rest). A member that is not
applicable makes the composite not applicable (gated as a fail, like every N/A).
"""

from __future__ import annotations

import time

from certcascade.core.interfaces import Verifier
from certcascade.core.types import ExecResult, ExecTask, VerifierResult


class AllVerifier:
    def __init__(self, verifier_id: str, members: list[Verifier]) -> None:
        self.id = verifier_id
        self.members = members

    def verify(self, task: ExecTask, result: ExecResult) -> VerifierResult:
        t0 = time.perf_counter()
        cost = tin = tout = 0.0
        evidence: dict = {}
        for m in self.members:
            r = m.verify(task, result)
            cost += r.cost_usd
            tin += r.tokens_in
            tout += r.tokens_out
            evidence[m.id] = {"passed": r.passed, "applicable": r.applicable}
            if not r.applicable or not r.passed:
                return VerifierResult(verifier_id=self.id, passed=False,
                                      applicable=r.applicable, cost_usd=cost,
                                      tokens_in=int(tin), tokens_out=int(tout),
                                      latency_ms=(time.perf_counter() - t0) * 1000,
                                      evidence=evidence)
        return VerifierResult(verifier_id=self.id, passed=True, cost_usd=cost,
                              tokens_in=int(tin), tokens_out=int(tout),
                              latency_ms=(time.perf_counter() - t0) * 1000, evidence=evidence)


def combine(member_rows: list[tuple[int, int, float]]) -> tuple[int, int, float]:
    """(applicable, passed, cost) of a composite from its members' stored verdicts."""
    applicable = int(all(a for a, _, _ in member_rows))
    passed = int(applicable and all(p for _, p, _ in member_rows))
    return applicable, passed, sum(c for _, _, c in member_rows)
