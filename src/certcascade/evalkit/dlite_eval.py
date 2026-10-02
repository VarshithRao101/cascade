"""Setup D-lite evaluation (P2): replay against baselines + guarantee-validity re-splits.

1. Replay: estimator (trained on train) scores validation items; the calibrated policy
   routes them; correctness/cost come from the label matrix (exact replay, D-025).
2. Validity: pool calibration ∪ validation, re-split R times into (cal', test'),
   recalibrate on cal' (candidate order still from train), and measure the realized
   excess error on test' per family. The fraction of re-splits with ANY family above ε
   should be <= δ (docs/11 §8). Test' is finite, so this check is itself noisy.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from certcascade.calibration.bounds import clopper_pearson_lcb
from certcascade.calibration.fit import CalPoint, calibrate, evaluate_policy, simulate
from certcascade.calibration.n1 import attach_verdicts
from certcascade.estimator import DifficultyEstimator
from certcascade.evalkit.calibrate_run import to_points
from certcascade.evalkit.matrix import executor_order, load_matrix, load_verifier_matrix
from certcascade.router.policy import CalibratedPolicy
from certcascade.runtime import Runtime


@dataclass
class ReplayRow:
    setup: str
    n: int
    acc: float
    excess: float
    usd_per_1k: float
    share: dict[str, float]


@dataclass
class ValidityReport:
    resplits: int
    violations: int  # raw: realized held-out excess > ε (noisy for small halves)
    rate: float
    epsilon: float
    delta: float
    significant: int = 0  # held-out excess > ε with 95% confidence (Clopper–Pearson LCB)
    excess_by_family: dict[str, list[float]] = field(default_factory=dict)
    cost_ratio_vs_strong: list[float] = field(default_factory=list)


def _replay(points: list[CalPoint], policy: CalibratedPolicy, executors: list[str],
            setup: str) -> ReplayRow:
    strong = executors[-1]
    used: list[str] = []
    costs: list[float] = []
    for p in points:
        if setup == "A":
            used.append(strong)
            costs.append(p.cost[strong])
        elif setup == "A0":
            used.append(executors[0])
            costs.append(p.cost[executors[0]])
        else:
            # The current policy end to end: route, and verify/escalate where the family's
            # certificate includes it (N1). Cost includes checks and escalations.
            tp = policy.for_task(p.task_type)
            if tp is None:
                used.append(strong)
                costs.append(p.cost[strong])
            else:
                o = simulate(p, tp)
                used.append(o.executor)
                costs.append(o.cost)
    n = len(points)
    acc = sum(p.correct[e] for p, e in zip(points, used, strict=True)) / n
    excess = sum((not p.correct[e]) and p.correct[strong]
                 for p, e in zip(points, used, strict=True)) / n
    cost = sum(costs) / n * 1000
    share = {e: used.count(e) / n for e in executors}
    return ReplayRow(setup, n, acc, excess, cost, share)


def replay_validation(rt: Runtime, policy: CalibratedPolicy,
                      est: DifficultyEstimator) -> list[ReplayRow]:
    ex = executor_order(rt.cfg)
    val = to_points(est, load_matrix(rt.db, ["validation"], ex))
    attach_verdicts(val, load_verifier_matrix(rt.db))
    return [_replay(val, policy, ex, s) for s in ("A", "A0", "D")]


def validity_resplits(rt: Runtime, est: DifficultyEstimator, epsilon: float, delta: float,
                      resplits: int = 20, seed: int = 20261002,
                      guarantee: str = "G-rel", margin: bool = True) -> ValidityReport:
    ex = executor_order(rt.cfg)
    train = to_points(est, load_matrix(rt.db, ["train"], ex))
    pool = to_points(est, load_matrix(rt.db, ["calibration", "validation"], ex))
    n_cal = len(load_matrix(rt.db, ["calibration"], ex))
    rng = random.Random(seed)
    rep = ValidityReport(resplits, 0, 0.0, epsilon, delta)
    for _ in range(resplits):
        shuffled = pool[:]
        rng.shuffle(shuffled)
        cal, test = shuffled[:n_cal], shuffled[n_cal:]
        pol = calibrate(train, cal, ex, epsilon, delta, guarantee, margin, 100, est.version)
        violated = significant = False
        cost_d = cost_a = 0.0
        for fam, tp in pol.tasks.items():
            if tp.pooled_into:
                continue
            members = pol.meta["families"][fam]
            pts = [p for p in test if p.task_type in members]
            if not pts:
                continue
            k, c, _ = evaluate_policy(pts, tp)
            rate = k / len(pts)
            rep.excess_by_family.setdefault(fam, []).append(rate)
            violated |= tp.certified and rate > epsilon
            significant |= tp.certified and clopper_pearson_lcb(k, len(pts), 0.05) > epsilon
            cost_d += c * len(pts)
            cost_a += sum(p.cost[ex[-1]] for p in pts)
        rep.violations += violated
        rep.significant += significant
        rep.cost_ratio_vs_strong.append(cost_d / cost_a if cost_a else 1.0)
    rep.rate = rep.violations / resplits
    return rep


def format_report(rows: list[ReplayRow], vr: ValidityReport) -> str:
    lines = ["Replay on 'validation' (label + verifier matrix; D = current policy incl. N1 "
             "verify/escalate; G-rel = excess error vs strong-only)",
             "| Setup | n | accuracy | excess vs strong | $/1k q | executor share |",
             "|---|---|---|---|---|---|"]
    for r in rows:
        share = ", ".join(f"{k} {v:.0%}" for k, v in r.share.items())
        lines.append(f"| {r.setup} | {r.n} | {r.acc:.1%} | {r.excess:.1%} | "
                     f"{r.usd_per_1k:.4f} | {share} |")
    cr = sorted(vr.cost_ratio_vs_strong)
    lines += [
        "",
        f"Guarantee validity over {vr.resplits} re-splits of calibration+validation: "
        f"raw exceedances {vr.violations} ({vr.rate:.0%}); statistically significant "
        f"violations {vr.significant} ({vr.significant / vr.resplits:.0%}); delta {vr.delta:.0%}. "
        "Raw exceedance on small held-out halves is noisy by construction; the guarantee "
        "concerns the population risk (validated on synthetic worlds in tests).",
        "Realized excess error per family on held-out halves (min / median / max): " + "; ".join(
            f"{f} {min(v):.1%} / {sorted(v)[len(v) // 2]:.1%} / {max(v):.1%}"
            for f, v in sorted(vr.excess_by_family.items())),
        f"D-lite cost as a fraction of strong-only on held-out halves: median "
        f"{cr[len(cr) // 2]:.2f} (min {cr[0]:.2f}, max {cr[-1]:.2f})",
    ]
    return "\n".join(lines)
