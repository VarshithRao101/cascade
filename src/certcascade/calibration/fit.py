"""Certified boundary calibration per task type (docs/08 §3–4; N3 base).

For each task family (a task type, or a pool of small ones):
 1. candidates = all non-decreasing cut-point vectors on a grid;
 2. ORDER candidates by expected cost on the TRAIN split, most expensive first (conservative
    -> permissive). The order never looks at calibration data, which keeps LTT valid;
 3. fixed-sequence test on the CALIBRATION split: H0 risk > ε, exact binomial p-value,
    level δ / (number of families) (Bonferroni);
 4. among certified candidates pick the cheapest on calibration (all certified candidates
    are simultaneously valid under FWER control);
 5. if nothing is certified, fall back to strongest-only (always certified under G-rel).
Loss (per item, delivered answer from executor e):
    G-rel: 1[e wrong AND strongest right]   (excess error vs strong-only, D-013)
    G-abs: 1[e wrong]
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass

from certcascade.calibration.bounds import p_value
from certcascade.calibration.ltt import fixed_sequence, split_delta
from certcascade.core.ids import sha
from certcascade.router.policy import CalibratedPolicy, TaskPolicy

GRID_STEP = 0.25


@dataclass
class CalPoint:
    """One labeled item with its estimate: what routing needs to evaluate a policy."""
    item_id: str
    task_type: str
    score: float
    uncertainty: float
    correct: dict[str, int]
    cost: dict[str, float]


def _loss(p: CalPoint, ex: str, strongest: str, guarantee: str) -> int:
    wrong = not p.correct[ex]
    if guarantee == "G-abs":
        return int(wrong)
    return int(wrong and p.correct[strongest] == 1)


def evaluate_policy(points: Sequence[CalPoint], pol: TaskPolicy) -> tuple[int, float, list[int]]:
    """(k errors, mean cost, executor index per point) under the policy's loss."""
    strongest = pol.executors[-1]
    k, cost, idxs = 0, 0.0, []
    for p in points:
        i, _ = pol.route(p.score, p.uncertainty)
        ex = pol.executors[i]
        k += _loss(p, ex, strongest, pol.guarantee)
        cost += p.cost[ex]
        idxs.append(i)
    return k, (cost / len(points) if points else 0.0), idxs


def candidate_cuts(n_exec: int, step: float = GRID_STEP) -> list[tuple[float, ...]]:
    grid = [round(i * step, 4) for i in range(int(10 / step) + 1)]
    return list(itertools.combinations_with_replacement(grid, n_exec - 1))


def calibrate_family(train: Sequence[CalPoint], cal: Sequence[CalPoint], executors: list[str],
                     epsilon: float, delta_family: float, guarantee: str = "G-rel",
                     margin: bool = True, task_type: str = "?") -> TaskPolicy:
    def mk(cuts) -> TaskPolicy:
        return TaskPolicy(task_type, executors, list(cuts), margin=margin, epsilon=epsilon,
                          delta=delta_family, guarantee=guarantee)

    cands = candidate_cuts(len(executors))
    # Conservative -> permissive, ordered on TRAIN only (never on calibration data).
    order = sorted(cands, key=lambda c: (-evaluate_policy(train, mk(c))[1], c))
    n = len(cal)
    cache: dict[tuple, tuple[int, float]] = {}

    def p_of(c) -> float:
        k, cost, _ = evaluate_policy(cal, mk(c))
        cache[c] = (k, cost)
        return p_value(k, n, epsilon)

    res = fixed_sequence(order, p_of, delta_family)
    if res.certified:
        best = min(res.certified, key=lambda c: (cache[c][1], c))
        k, _ = cache[best]
        pol = mk(best)
        pol.certified, pol.n, pol.k, pol.p_value = True, n, k, p_value(k, n, epsilon)
        pol.note = (f"{len(res.certified)} of {len(order)} candidates certified "
                    f"(stopped at {res.stopped_at})")
        return pol
    # Fallback: strongest-only (cuts at 0 send every score to the last executor).
    pol = mk([0.0] * (len(executors) - 1))
    k, _, _ = evaluate_policy(cal, pol)
    pol.n, pol.k, pol.p_value = n, k, p_value(k, n, epsilon)
    pol.certified = pol.p_value <= delta_family
    pol.note = "no candidate certified; strongest-only fallback"
    return pol


def calibrate(train: Sequence[CalPoint], cal: Sequence[CalPoint], executors: list[str],
              epsilon: float, delta: float, guarantee: str = "G-rel", margin: bool = True,
              min_family_n: int = 100, estimator_version: str = "") -> CalibratedPolicy:
    """Calibrate every task type; types with fewer than `min_family_n` calibration items are
    pooled into one shared family (spec H6: rare types borrow calibration data)."""
    types = sorted({p.task_type for p in cal})
    small = [t for t in types if sum(p.task_type == t for p in cal) < min_family_n]
    families: dict[str, list[str]] = {t: [t] for t in types if t not in small}
    if small:
        families["pooled"] = small
    d_fam = split_delta(delta, len(families))
    tasks: dict[str, TaskPolicy] = {}
    for fam, members in families.items():
        tr = [p for p in train if p.task_type in members]
        ca = [p for p in cal if p.task_type in members]
        pol = calibrate_family(tr, ca, executors, epsilon, d_fam, guarantee, margin, fam)
        tasks[fam] = pol
        if fam == "pooled":
            for t in members:
                tasks[t] = TaskPolicy(t, executors, pol.cuts, margin, pol.certified, epsilon,
                                      d_fam, guarantee, pol.n, pol.k, pol.p_value,
                                      pooled_into="pooled", note="pooled family")
    cal_hash = sha("|".join(sorted(p.item_id for p in cal)), 16)
    return CalibratedPolicy(tasks, estimator_version, cal_hash,
                            meta={"epsilon": epsilon, "delta": delta, "families": families,
                                  "delta_per_family": d_fam, "guarantee": guarantee,
                                  "grid_step": GRID_STEP, "margin": margin})
