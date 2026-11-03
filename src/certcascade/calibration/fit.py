"""Certified boundary calibration per task type (docs/08 §3–4; N3 base).

For each task family (a task type, or a pool of small ones):
 1. candidates = all non-decreasing cut-point vectors on a grid, each with and without
    verify-and-escalate when a verifier pairing exists (N1, P4);
 2. ORDER candidates conservative -> permissive using the TRAIN split only: by estimated
    risk ascending, ties most expensive first (D-041; P2 ordered by cost, which stops the
    sequence early once verify and no-verify candidates are mixed). The order never looks
    at calibration data, which keeps LTT valid;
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
import math
import os
from collections.abc import Sequence
from dataclasses import dataclass, field

from certcascade.calibration.bounds import p_value
from certcascade.calibration.ltt import fixed_sequence, split_delta
from certcascade.certificate import traffic_mix
from certcascade.core.ids import sha
from certcascade.router.policy import CalibratedPolicy, TaskPolicy

GRID_STEP = 0.25
ORDER_BY = "risk"  # fixed-sequence order: "risk" (D-041, P4) or "cost" (P2 original)
SKIP_REDUNDANT = True  # D-086 ablation flag: skip an agreement check that must fail
# verifier id -> partner executor for every `agreement` verifier; filled by build_verifiers.
AGREE_PARTNERS: dict[str, str] = {}
# D-089: offer the verify + local tie-break mode; set by build_runtime when a `tiebreak:` model
# is configured. Certification still decides per family whether it is used.
TIEBREAK_DEFAULT = False


def redundant_pairs(pairing: dict[str, str],
                    partners: dict[str, str] | None = None) -> list[list[str]]:
    """[e, p] where e is checked by agreement with p and p by agreement with e (D-086)."""
    partners = AGREE_PARTNERS if partners is None else partners
    return [[e, partners[v]] for e, v in sorted(pairing.items())
            if v in partners and partners.get(pairing.get(partners[v], "")) == e]


@dataclass
class CalPoint:
    """One labeled item with its estimate: what routing needs to evaluate a policy."""
    item_id: str
    task_type: str
    score: float
    uncertainty: float
    correct: dict[str, int]
    cost: dict[str, float]
    # N1 (P4): verifier verdict / cost on each executor's answer: {executor: {verifier: x}}
    vpass: dict[str, dict[str, int]] = field(default_factory=dict)
    vcost: dict[str, dict[str, float]] = field(default_factory=dict)
    # D-089 tie-break: the cheap executor whose answer the local model agrees with (exactly
    # one of the disagreeing pair), None if no majority; tb_known = a local answer exists.
    tb: str | None = None
    tb_known: bool = False
    tb_cost: float = 0.0


@dataclass
class Outcome:
    executor: str  # who delivered the answer
    cost: float  # generations + checks along the path
    escalations: int
    verified_pass: bool  # delivered because a verifier passed it
    entry: int  # index of the executor the router picked first


def simulate(p: CalPoint, pol: TaskPolicy, entry: int | None = None) -> Outcome:
    """Replay one item through route -> generate -> verify -> accept/escalate using its
    labels (exact replay; the online pipeline applies the same rule). `entry` overrides
    the routed entry executor (used to precompute per-entry outcomes)."""
    i = pol.route(p.score, p.uncertainty)[0] if entry is None else entry
    entry, cost, esc, voted = i, 0.0, 0, False
    while True:
        ex = pol.executors[i]
        cost += p.cost[ex]
        vid = pol.verifier_for(i)
        if vid is None:
            return Outcome(ex, cost, esc, False, entry)
        cost += p.vcost.get(ex, {}).get(vid, 0.0)
        if p.vpass.get(ex, {}).get(vid, 0):
            return Outcome(ex, cost, esc, True, entry)
        partner = pol.tiebreak_after(i)
        if partner is not None and not voted:  # D-089: one local vote per item
            voted = True
            cost += p.tb_cost
            if p.tb in (ex, partner):  # the partner's answer was already paid as the check
                return Outcome(p.tb, cost, esc, True, entry)
        i, esc = pol.step_after_fail(i, esc)


def needs_tiebreak(p: CalPoint, pol: TaskPolicy) -> bool:
    """True when the policy's path for p can reach a tie-break vote (used to require that
    every such calibration item has a recorded local answer before certifying)."""
    pv = TaskPolicy(pol.task_type, pol.executors, pol.cuts, pol.margin, verify=True,
                    pairing=pol.pairing, max_escalations=pol.max_escalations,
                    redundant=pol.redundant, tiebreak=True)
    for i in range(len(pol.executors) - 1):
        vid = pv.verifier_for(i)
        if vid and pv.tiebreak_after(i) and not p.vpass.get(pol.executors[i], {}).get(vid, 0):
            return True
    return False


def _loss(p: CalPoint, ex: str, strongest: str, guarantee: str) -> int:
    wrong = not p.correct[ex]
    if guarantee == "G-abs":
        return int(wrong)
    return int(wrong and p.correct[strongest] == 1)


def evaluate_policy(points: Sequence[CalPoint], pol: TaskPolicy) -> tuple[int, float, list[int]]:
    """(k errors, mean cost, executor index per point) under the policy's loss."""
    """Index = the ENTRY executor (where the router sent the item first)."""
    strongest = pol.executors[-1]
    k, cost, idxs = 0, 0.0, []
    for p in points:
        if pol.verify:
            o = simulate(p, pol)
            ex, c, i = o.executor, o.cost, o.entry
        else:
            i, _ = pol.route(p.score, p.uncertainty)
            ex = pol.executors[i]
            c = p.cost[ex]
        k += _loss(p, ex, strongest, pol.guarantee)
        cost += c
        idxs.append(i)
    return k, (cost / len(points) if points else 0.0), idxs


def candidate_cuts(n_exec: int, step: float = GRID_STEP) -> list[tuple[float, ...]]:
    grid = [round(i * step, 4) for i in range(int(10 / step) + 1)]
    return list(itertools.combinations_with_replacement(grid, n_exec - 1))


def _fast_evaluator(points: Sequence[CalPoint], mk, executors: list[str]):
    """c=(cuts, mode) -> (k losses, mean cost), identical to evaluate_policy(points, mk(c)).
    mode: 0 / False = route only, 1 / True = verify-and-escalate, 2 = verify + tie-break."""
    E = len(executors)
    tables: dict[int, list[list[tuple[int, float]]]] = {}
    routes: dict[tuple, list[int]] = {}

    def table(verify: int) -> list[list[tuple[int, float]]]:
        if verify not in tables:
            pol = mk(((0.0,) * (E - 1), verify))
            strongest = executors[-1]
            rows = []
            for p in points:
                row = []
                for i in range(E):
                    o = simulate(p, pol, i)
                    row.append((_loss(p, o.executor, strongest, pol.guarantee), o.cost))
                rows.append(row)
            tables[verify] = rows
        return tables[verify]

    def evaluate(c) -> tuple[int, float]:
        cuts, verify = c
        if cuts not in routes:
            probe = mk((cuts, False))
            routes[cuts] = [probe.route(p.score, p.uncertainty)[0] for p in points]
        t = table(verify)
        k = cost = 0.0
        for row, i in zip(t, routes[cuts], strict=True):
            k += row[i][0]
            cost += row[i][1]
        return int(k), (cost / len(points) if points else 0.0)

    return evaluate


def calibrate_family(train: Sequence[CalPoint], cal: Sequence[CalPoint], executors: list[str],
                     epsilon: float, delta_family: float, guarantee: str = "G-rel",
                     margin: bool = True, task_type: str = "?",
                     pairing: dict[str, str] | None = None,
                     max_escalations: int = 2, tiebreak: bool = False) -> TaskPolicy:
    """Candidates = cut vectors x {no verification, verify-and-escalate with `pairing`,
    verify-and-escalate + local tie-break (D-089)} (verify modes only when a pairing exists;
    tie-break only when `tiebreak` and every calibration item that can reach a vote has a
    recorded local answer). One fixed sequence over all of them; the certificate is on the
    delivered answer of the whole pipeline (N1, end to end)."""
    pairing = dict(pairing or {})
    redundant = redundant_pairs(pairing) if SKIP_REDUNDANT else []

    def mk(c) -> TaskPolicy:
        cuts, mode = c
        verify = bool(mode)
        return TaskPolicy(task_type, executors, list(cuts), margin=margin, epsilon=epsilon,
                          delta=delta_family, guarantee=guarantee, verify=verify,
                          pairing=pairing if verify else {}, max_escalations=max_escalations,
                          redundant=redundant if verify else [], tiebreak=mode == 2)

    modes: list = [False, True] if pairing and max_escalations >= 1 else [False]
    if tiebreak and True in modes and redundant:
        probe = mk(((0.0,) * (len(executors) - 1), 2))
        need = [p for p in cal if needs_tiebreak(p, probe)]
        if need and all(p.tb_known for p in need):
            modes.append(2)
    cands = [(c, v) for c in candidate_cuts(len(executors)) for v in modes]
    # Outcomes depend only on (entry executor, mode), so precompute them once per point;
    # a candidate then costs one routing pass (same numbers as evaluate_policy).
    tr_eval, cal_eval = _fast_evaluator(train, mk, executors), _fast_evaluator(cal, mk, executors)
    # Conservative -> permissive, ordered on TRAIN only (never on calibration data).
    if ORDER_BY == "risk":
        # Estimated risk on TRAIN ascending (ties: more expensive first). Still independent
        # of the calibration data, so the fixed-sequence FWER guarantee is unchanged.
        order = sorted(cands, key=lambda c: (tr_eval(c)[0], -tr_eval(c)[1], c))
    else:
        order = sorted(cands, key=lambda c: (-tr_eval(c)[1], c))
    n = len(cal)
    cache: dict[tuple, tuple[int, float]] = {}

    r = math.ceil(HEADROOM * n)  # D-102: reserved slack for zero-label transfer (N6)

    def p_of(c) -> float:
        k, cost = cal_eval(c)
        cache[c] = (k, cost)
        return p_value(k + r, n, epsilon)  # stricter than k alone: validity is unchanged

    res = fixed_sequence(order, p_of, delta_family)
    if res.certified:
        best = min(res.certified, key=lambda c: (cache[c][1], c))
        k, _ = cache[best]
        pol = mk(best)
        pol.certified, pol.n, pol.k, pol.p_value = True, n, k, p_value(k, n, epsilon)
        pol.headroom = r
        pol.note = (f"{len(res.certified)} of {len(order)} candidates certified "
                    f"(stopped at {res.stopped_at})")
        return pol
    # Fallback: strongest-only (cuts at 0 send every score to the last executor).
    pol = mk(((0.0,) * (len(executors) - 1), False))
    k, _, _ = evaluate_policy(cal, pol)
    pol.n, pol.k, pol.p_value = n, k, p_value(k, n, epsilon)
    pol.certified = pol.p_value <= delta_family
    pol.note = "no candidate certified; strongest-only fallback"
    return pol


def families_for(cal: Sequence[CalPoint], min_family_n: int = 100) -> dict[str, list[str]]:
    """Task families: each task type with >= min_family_n calibration items is its own
    family; the rest share one 'pooled' family (spec H6: rare types borrow data)."""
    types = sorted({p.task_type for p in cal})
    small = [t for t in types if sum(p.task_type == t for p in cal) < min_family_n]
    families: dict[str, list[str]] = {t: [t] for t in types if t not in small}
    if small:
        families["pooled"] = small
    return families


# D-102 headroom certificates: certify with r = ceil(HEADROOM * n) reserved extra errors, so a
# later change of up to r delivered answers keeps the certificate with zero labels (N6).
# Costs a little routing slack; 0 = off (cost-optimal, no slack). Experiments: env var.
HEADROOM = float(os.environ.get("CASCADE_HEADROOM", "0") or 0)
PRUNE_DOMINATED = True  # D-085 ablation flag: drop dominated executors from a family's ladder
PRUNE_MIN_TRAIN = 30  # need this many complete TRAIN points per family before pruning
# D-131 ablation flag (off: every reported main-suite result uses the D-085 rule): an executor
# is also dropped when an EARLIER kept one dominates it. On the hard suite the price order put
# t1b before t1a, and t1b is both more accurate and cheaper, so t1a stayed as a useless rung.
PRUNE_SYMMETRIC = os.environ.get("CASCADE_PRUNE_SYMMETRIC", "0") == "1"


def prune_ladder(train: Sequence[CalPoint], executors: list[str],
                 min_n: int = PRUNE_MIN_TRAIN, symmetric: bool | None = None) -> list[str]:
    """Drop every non-strongest executor that a LATER executor dominates on TRAIN: the later
    one is at least as accurate AND no dearer per correct answer (mean cost / accuracy, over
    items labelled for all executors). Uses TRAIN only, so the calibration-split certificate
    stays valid (like the LTT order). Example (2026-10-05, code, train): mid tier 70% at
    $3.32/1k ($4.74 per 1k correct) vs strongest 88% at $3.43/1k ($3.92): escalating into
    the mid tier only adds errors, which kept every cheap code route from certifying."""
    pts = [p for p in train if all(e in p.correct and e in p.cost for e in executors)]
    if len(pts) < min_n:
        return list(executors)
    acc = {e: sum(p.correct[e] for p in pts) / len(pts) for e in executors}
    cost = {e: sum(p.cost[e] for p in pts) / len(pts) for e in executors}
    per_ok = {e: cost[e] / acc[e] if acc[e] > 0 else float("inf") for e in executors}
    symmetric = PRUNE_SYMMETRIC if symmetric is None else symmetric

    def dominates(h: str, e: str) -> bool:
        return acc[h] >= acc[e] and per_ok[h] <= per_ok[e]

    keep: list[str] = []
    for i, e in enumerate(executors[:-1]):
        if any(dominates(h, e) for h in executors[i + 1:]):
            continue
        if symmetric and any(dominates(h, e) for h in keep):
            continue
        keep.append(e)
    return keep + [executors[-1]]


VALUE_DELTA = os.environ.get("CASCADE_VALUE_DELTA", "0") == "1"  # D-103 ablation flag (N7)


def value_weighted_delta(train: Sequence[CalPoint], families: dict[str, list[str]],
                         executors: list[str], delta: float, floor: float = 0.25
                         ) -> dict[str, float]:
    """N7 (D-103): split the risk budget delta across families in proportion to the money
    a certificate can save there (TRAIN traffic share x mean gap between the strongest and
    the cheapest executor's cost), with a floor of `floor` x the equal share so no family is
    starved. Uses TRAIN only, fixed before the calibration data is seen, and the parts sum
    to delta, so the union bound (Bonferroni) and the guarantee are unchanged."""
    strongest = executors[-1]
    raw = {}
    for fam, members in families.items():
        pts = [p for p in train if p.task_type in members]
        if not pts:
            raw[fam] = 0.0
            continue
        share = len(pts) / max(1, len(train))
        gap = sum(p.cost[strongest] - min(p.cost[e] for e in executors) for p in pts) / len(pts)
        raw[fam] = share * max(0.0, gap)
    mean = sum(raw.values()) / max(1, len(raw))
    w = {f: max(v, floor * mean) for f, v in raw.items()}
    tot = sum(w.values()) or 1.0
    return {f: delta * v / tot for f, v in w.items()}


def calibrate(train: Sequence[CalPoint], cal: Sequence[CalPoint], executors: list[str],
              epsilon: float, delta: float, guarantee: str = "G-rel", margin: bool = True,
              min_family_n: int = 100, estimator_version: str = "",
              pairings: dict[str, dict[str, str]] | None = None,
              max_escalations: int = 2, prune: bool | None = None,
              tiebreak: bool | None = None) -> CalibratedPolicy:
    """Calibrate every task family. `pairings` ({family: {executor: verifier}}, N1) adds
    verify-and-escalate candidates for that family. `prune` (default PRUNE_DOMINATED) gives
    each family its own ladder without TRAIN-dominated executors (D-085)."""
    families = families_for(cal, min_family_n)
    pairings = pairings or {}
    prune = PRUNE_DOMINATED if prune is None else prune
    tiebreak = TIEBREAK_DEFAULT if tiebreak is None else tiebreak
    d_fam = split_delta(delta, len(families))
    d_of = (value_weighted_delta(train, families, executors, delta) if VALUE_DELTA
            else dict.fromkeys(families, d_fam))
    tasks: dict[str, TaskPolicy] = {}
    ladders: dict[str, list[str]] = {}
    mix_ref: dict[str, dict] = {}  # D-101: calibration score mix per family (drift monitor)
    for fam, members in families.items():
        tr = [p for p in train if p.task_type in members]
        ca = [p for p in cal if p.task_type in members]
        mix_ref[fam] = traffic_mix.reference([p.score for p in ca])
        ladder = prune_ladder(tr, executors) if prune else list(executors)
        ladders[fam] = ladder
        pair = {e: v for e, v in (pairings.get(fam) or {}).items() if e in ladder} or None
        pol = calibrate_family(tr, ca, ladder, epsilon, d_of[fam], guarantee, margin, fam,
                               pair, max_escalations, tiebreak)
        tasks[fam] = pol
        if fam == "pooled":
            for t in members:
                tasks[t] = TaskPolicy(t, ladder, pol.cuts, margin, pol.certified, epsilon,
                                      d_of[fam], guarantee, pol.n, pol.k, pol.p_value,
                                      pooled_into="pooled", note="pooled family",
                                      verify=pol.verify, pairing=dict(pol.pairing),
                                      max_escalations=max_escalations,
                                      redundant=[list(r) for r in pol.redundant],
                                      tiebreak=pol.tiebreak)
    cal_hash = sha("|".join(sorted(p.item_id for p in cal)), 16)
    return CalibratedPolicy(tasks, estimator_version, cal_hash,
                            meta={"epsilon": epsilon, "delta": delta, "families": families,
                                  "delta_per_family": d_fam, "delta_by_family": d_of,
                                  "guarantee": guarantee,
                                  "grid_step": GRID_STEP, "margin": margin,
                                  "pairings": pairings, "ladders": ladders, "prune": prune,
                                  "max_escalations": max_escalations, "tiebreak": tiebreak,
                                  "mix_ref": mix_ref})
