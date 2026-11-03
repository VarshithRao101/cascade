"""Dry-run cost estimation and the spend-approval guard (CLAUDE.md rules; docs/21).

Every paid job is first estimated. The estimate gets an approval code (a hash of the exact
plan + prices version). A paid run only starts if that code is passed back, so an
approval always refers to a specific, reviewed plan.
All token counts here are ESTIMATES (input ≈ chars/4 + system prompt; output from
per-task assumptions below).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from certcascade.concise.style import SHARED_PREPROMPT
from certcascade.config.schema import CascadeConfig
from certcascade.core.ids import sha
from certcascade.ledger.costs import Pricer

# ASSUMPTION: expected output tokens per task type (concise pre-prompt in force).
OUT_TOKENS_ASSUMED = {"math": 350, "mc": 60, "code": 400, "factual": 60, "chat": 150,
                      "reasoning": 300, "other": 200, "judge": 20,
                      # D-120 hard suite, ASSUMED until a pilot measures them
                      "math_hard": 3000, "mc_hard": 1200, "code_hard": 2500}
CONTINUATION_MARGIN = 1.10  # ASSUMPTION: +10% for truncation continuations and retries


@dataclass
class PlanItem:
    submodel_id: str
    task_type: str
    n_queries: int
    avg_input_chars: float


@dataclass
class Estimate:
    items: list[dict] = field(default_factory=list)
    total_usd: float = 0.0
    total_calls: int = 0
    total_in: int = 0
    total_out: int = 0
    price_version: str = ""
    paid: bool = False
    approval_code: str = ""
    left_calls: int | None = None  # resumable plans: calls not yet made (finished ones skip)
    left_usd: float = 0.0

    def table(self) -> str:
        lines = [f"{'submodel':<16}{'task':<10}{'calls':>7}{'tok_in':>10}{'tok_out':>10}"
                 f"{'USD':>12}"]
        for it in self.items:
            lines.append(f"{it['submodel']:<16}{it['task']:<10}{it['calls']:>7}"
                         f"{it['tok_in']:>10}{it['tok_out']:>10}{it['usd']:>12.4f}")
        lines.append(f"{'TOTAL':<26}{self.total_calls:>7}{self.total_in:>10}{self.total_out:>10}"
                     f"{self.total_usd:>12.4f}")
        lines.append(f"ESTIMATE (assumed output lengths, +{CONTINUATION_MARGIN - 1:.0%} margin); "
                     f"prices {self.price_version}; paid={self.paid}")
        if self.left_calls is not None:
            lines.append(f"Still to run: {self.left_calls} calls, ${self.left_usd:.4f} "
                         f"(finished calls are skipped)")
        if self.paid:
            lines.append(f"Approval code for this exact plan: {self.approval_code}")
        return "\n".join(lines)


def _provider_kind(cfg: CascadeConfig, model_id: str) -> str:
    """Provider kind of a submodel, or of a judge verifier's model (priced under its id)."""
    try:
        _, sm = cfg.models.submodel(model_id)
        return cfg.models.providers[sm.provider].kind
    except KeyError:
        v = next(v for v in cfg.verifiers.verifiers if v.id == model_id)
        return cfg.models.providers[v.provider].kind


def estimate(cfg: CascadeConfig, plan: list[PlanItem]) -> Estimate:
    pricer = Pricer(cfg.prices)
    sys_tokens = len(SHARED_PREPROMPT) // 4
    est = Estimate(price_version=pricer.version)
    for p in plan:
        kind = _provider_kind(cfg, p.submodel_id)
        tin = int((p.avg_input_chars / 4 + sys_tokens) * p.n_queries * CONTINUATION_MARGIN)
        tout = int(OUT_TOKENS_ASSUMED.get(p.task_type, 200) * p.n_queries * CONTINUATION_MARGIN)
        usd = pricer.cost(p.submodel_id, tin, tout)
        est.items.append({"submodel": p.submodel_id, "task": p.task_type, "calls": p.n_queries,
                          "tok_in": tin, "tok_out": tout, "usd": usd, "kind": kind})
        est.total_usd += usd
        est.total_calls += p.n_queries
        est.total_in += tin
        est.total_out += tout
        est.paid = est.paid or kind != "mock"
    blob = json.dumps({"items": est.items, "prices": est.price_version}, sort_keys=True)
    est.approval_code = sha(blob, 8)
    return est


class ApprovalRequired(Exception):
    pass


def check_approval(est: Estimate, approval_code: str | None) -> None:
    """Mock-only plans need no approval. Paid plans need the exact approval code."""
    if not est.paid:
        return
    if approval_code != est.approval_code:
        raise ApprovalRequired(
            "This plan makes PAID calls. Review the estimate, then re-run with "
            f"--approve {est.approval_code}\n" + est.table())
