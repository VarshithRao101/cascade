"""Break-even gate evaluation (P5): replay validation with and without S3a/S3b.

Gates only ever send a query to the strongest executor, so G-rel excess can only go down;
the question is whether they save money (they should, where the verify/escalate path is
expected to cost more than the strong model) and how often they fire. The estimator's
CPU cost saved by S3a is counted with prices.cpu_per_second.
"""

from __future__ import annotations

from dataclasses import dataclass

from certcascade.calibration.fit import CalPoint, simulate
from certcascade.router.breakeven import BreakEven
from certcascade.router.policy import CalibratedPolicy


@dataclass
class GateRow:
    setup: str
    n: int
    excess: float
    usd_per_1k: float
    s3a_rate: float
    s3b_rate: float


def replay_gates(points: list[CalPoint], texts: dict[str, str], policy: CalibratedPolicy,
                 be: BreakEven, use_s3a: bool, use_s3b: bool) -> GateRow:
    n = len(points)
    exc = cost = a_n = b_n = 0.0
    for p in points:
        tp = policy.for_task(p.task_type)
        strong = tp.executors[-1] if tp else next(iter(p.cost))
        if tp is None:
            ex, c = strong, p.cost[strong]
        elif use_s3a and be.s3a_bypass(texts.get(p.item_id, ""))[0]:
            ex, c = strong, p.cost[strong]
            a_n += 1
        else:
            idx, _ = tp.route(p.score, p.uncertainty)
            if use_s3b and tp.verify and be.s3b_strongest(tp, tp.task_type, idx)[0]:
                ex, c = strong, p.cost[strong]
                b_n += 1
            else:
                o = simulate(p, tp, idx)
                ex, c = o.executor, o.cost
        exc += (not p.correct[ex]) and p.correct[strong]
        cost += c
    name = "N1+N4 policy" + (" +S3a" if use_s3a else "") + (" +S3b" if use_s3b else "")
    return GateRow(name, n, exc / n, cost / n * 1000, a_n / n, b_n / n)


def format_gates(rows: list[GateRow]) -> str:
    lines = ["Break-even gates on validation (replay; gates only route to the strongest)",
             "| Setup | n | excess vs strong | $/1k q | S3a bypass | S3b to strongest |",
             "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r.setup} | {r.n} | {r.excess:.1%} | {r.usd_per_1k:.4f} | "
                     f"{r.s3a_rate:.1%} | {r.s3b_rate:.1%} |")
    return "\n".join(lines)
