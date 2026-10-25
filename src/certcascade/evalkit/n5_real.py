"""N5 on REAL model outputs: a silent model swap replayed from the label matrix (D-083).

No new model calls. A provider silently replaces executor OLD with model NEW behind the same
name; every answer OLD gives from then on is NEW's real, graded answer from the matrix.

  detection     behavioral test (D-077) on REAL probe answers recorded from the API models:
                OLD's baseline runs vs one NEW probe run -> p-value; the same test on a
                held-out OLD run measures the false-alarm side.
  harm          the calibrated certificate is replayed on the validation split with OLD
                swapped: `static` keeps routing to OLD (today's conformal cascades);
                `N5` revokes the cells that depend on OLD and fails safe to the next executor
                above it; `N5+recert` recalibrates on the swapped calibration split.
  recert cost   carry-over needs labels only where NEW's answer is not provably equivalent
                to OLD's (`equivalent`, a sound grader-level check); full recalibration
                relabels the whole calibration split.
Excess error is G-rel (wrong while the strongest executor is right), as everywhere else.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field

from certcascade.calibration.bounds import p_value
from certcascade.calibration.fit import AGREE_PARTNERS, CalPoint, calibrate, simulate
from certcascade.certificate.fingerprint import behavior_pvalue
from certcascade.certificate.recert import equivalent
from certcascade.router.policy import CalibratedPolicy, TaskPolicy

TRANSFER = True  # D-102 ablation flag: N6 zero-label per-family certificate transfer


@dataclass
class SwapResult:
    old: str
    new: str
    p_detect: float | None  # behavioral p-value of NEW's probe vs OLD's baseline
    p_false: float | None  # held-out OLD run vs the rest of OLD's baseline
    n_val: int
    traffic_old: float  # share of validation traffic whose entry executor is OLD
    excess: dict[str, float] = field(default_factory=dict)  # method -> realized excess
    cost: dict[str, float] = field(default_factory=dict)  # method -> $/1k queries
    certified_after: bool = False
    labels_carry: int = 0
    labels_full: int = 0
    p_data: float | None = None  # same test on data-driven canaries (D-083)
    flips_data: str = ""
    # N6 (D-102): zero-label per-family transfer. family -> (k_old, changed, n, kept?)
    transfer: dict[str, tuple[int, int, int, bool]] = field(default_factory=dict)


def transfer_certificate(policy: CalibratedPolicy, cal: list[CalPoint], old: str,
                         changed: set[str]) -> dict[str, tuple[int, int, int, bool]]:
    """N6 (D-102): zero-label transfer of each family's certificate across a swap of `old`.
    Only calibration items whose `old` answer changed can change their outcome, so the new
    excess-error count is at most k_old + (changed items of that family that can reach
    `old`). If the family's exact test still passes with that worst case, the certificate
    is kept with 0 labels; otherwise the family's `old` cells are revoked (fail-safe)."""
    out = {}
    for fam, tp in policy.tasks.items():
        if tp.pooled_into or not tp.certified:
            continue
        pts = [q for q in cal if (policy.for_task(q.task_type) or tp).task_type == tp.task_type]
        partners = {AGREE_PARTNERS.get(v) for v in (tp.pairing or {}).values()}
        reaches = old in tp.executors or old in partners  # as executor or agreement partner
        d = sum(1 for q in pts if q.item_id in changed) if reaches else 0
        n = tp.n or len(pts)
        k2 = tp.k + d
        out[fam] = (tp.k, d, n, p_value(k2, n, tp.epsilon) <= tp.delta)
    return out


def replay_transfer(points, policy, transfer, old, strongest):
    """Families kept by N6 route as before; the others revoke `old` (fail-safe)."""
    keep = {f for f, v in transfer.items() if v[3]}
    k = cost = 0.0
    for p in points:
        tp = _pick(policy, p)
        if tp is None:
            ex, c = strongest, p.cost[strongest]
        else:
            i = tp.route(p.score, p.uncertainty)[0]
            if tp.task_type not in keep and tp.executors[i] == old:
                while i < len(tp.executors) - 1 and tp.executors[i] == old:
                    i += 1
            if tp.verify:
                o = simulate(p, tp, entry=i)
                ex, c = o.executor, o.cost
            else:
                ex, c = tp.executors[i], p.cost[tp.executors[i]]
        k += int(not p.correct[ex] and p.correct[strongest])
        cost += c
    n = max(1, len(points))
    return k / n, cost / n * 1000


def swapped(points: list[CalPoint], old: str, new: str) -> list[CalPoint]:
    out = []
    for p in points:
        q = copy.deepcopy(p)
        q.correct[old] = p.correct[new]
        q.cost[old] = p.cost[new]
        q.vpass[old] = dict(p.vpass.get(new, {}))
        q.vcost[old] = dict(p.vcost.get(new, {}))
        out.append(q)
    return out


def _pick(policy: CalibratedPolicy, p: CalPoint) -> TaskPolicy | None:
    return policy.for_task(p.task_type)


def entry_share(points: list[CalPoint], policy: CalibratedPolicy, executor: str) -> float:
    """Share of traffic whose first (routed) executor is `executor`."""
    n = 0
    for p in points:
        tp = _pick(policy, p)
        if tp is not None and tp.executors[tp.route(p.score, p.uncertainty)[0]] == executor:
            n += 1
    return n / max(1, len(points))


def replay(points: list[CalPoint], policy: CalibratedPolicy, revoked: str | None,
           strongest: str) -> tuple[float, float, float]:
    """(excess error, $/1k, share of entries moved by the fail-safe)."""
    k = cost = hit = 0.0
    for p in points:
        tp = _pick(policy, p)
        if tp is None:  # uncalibrated family: strong-only
            ex, c = strongest, p.cost[strongest]
        else:
            i = tp.route(p.score, p.uncertainty)[0]
            if revoked is not None and tp.executors[i] == revoked:
                hit += 1
                while i < len(tp.executors) - 1 and tp.executors[i] == revoked:
                    i += 1  # fail-safe: the next executor above the revoked one
            if tp.verify:
                o = simulate(p, tp, entry=i)
                ex, c = o.executor, o.cost
            else:
                ex = tp.executors[i]
                c = p.cost[ex]
        k += int(not p.correct[ex] and p.correct[strongest])
        cost += c
    n = max(1, len(points))
    return k / n, cost / n * 1000, hit / n


def probe_pvalues(runs: dict[str, list[list[str]]], old: str, new: str
                  ) -> tuple[float | None, float | None]:
    base = runs.get(old, [])
    if len(base) < 2 or not runs.get(new):
        return None, None
    p_detect = behavior_pvalue(base, runs[new][0])[0]
    p_false = behavior_pvalue(base[:-1], base[-1])[0]
    return p_detect, p_false


def data_canary_pvalue(extracted: dict[tuple[str, str], str], canary_ids: list[str],
                       old: str, new: str) -> tuple[float | None, str]:
    """Behavioral test on data-driven canaries: OLD's recorded answers are the baseline,
    NEW's answers on the same items are the probe (one recorded answer each)."""
    base = [extracted.get((i, old), "") or "" for i in canary_ids]
    probe = [extracted.get((i, new), "") or "" for i in canary_ids]
    if not canary_ids:
        return None, ""
    p, flips, n = behavior_pvalue([base], probe)
    return p, f"{flips}/{n}"


def run_swap(policy: CalibratedPolicy, train: list[CalPoint], cal: list[CalPoint],
             val: list[CalPoint], executors: list[str], texts: dict[tuple[str, str], str],
             items: dict, runs: dict[str, list[list[str]]], old: str, new: str,
             extracted: dict[tuple[str, str], str] | None = None,
             canary_ids: list[str] | None = None) -> SwapResult:
    strongest = executors[-1]
    m = policy.meta
    sval = swapped(val, old, new)
    r = SwapResult(old, new, *probe_pvalues(runs, old, new), n_val=len(val),
                   traffic_old=entry_share(val, policy, old))
    if extracted is not None and canary_ids:
        r.p_data, r.flips_data = data_canary_pvalue(extracted, canary_ids, old, new)
    for name, pts, pol, rev in (("before swap", val, policy, None),
                                ("static", sval, policy, None),
                                ("N5 fail-safe", sval, policy, old)):
        e, c, _ = replay(pts, pol, rev, strongest)
        r.excess[name], r.cost[name] = e, c
    new_pol = calibrate(swapped(train, old, new), swapped(cal, old, new), executors,
                        m["epsilon"], m["delta"], m["guarantee"], m["margin"], 100,
                        policy.estimator_version, m.get("pairings") or {},
                        m.get("max_escalations", 2))
    e, c, _ = replay(sval, new_pol, None, strongest)
    r.excess["N5 + recert"], r.cost["N5 + recert"] = e, c
    r.certified_after = any(t.certified for t in new_pol.tasks.values())
    r.labels_full = len(cal)
    changed = {p.item_id for p in cal
               if not equivalent(items[p.item_id], texts.get((p.item_id, old), ""),
                                 texts.get((p.item_id, new), ""))}
    r.labels_carry = len(changed)
    if TRANSFER:
        r.transfer = transfer_certificate(policy, cal, old, changed)
        r.excess["N6 transfer"], r.cost["N6 transfer"] = replay_transfer(
            sval, policy, r.transfer, old, strongest)
    return r


def format_swaps(rows: list[SwapResult], eps: float) -> str:
    out = ["N5 on REAL model outputs: silent swaps replayed from the label matrix "
           f"(eps={eps}; G-rel excess on the validation split; no new model calls)", "",
           "| Swap (old <- new) | built-in probe p (swap) | built-in probe p (no swap) | "
           "data-canary p (flips) | traffic on old | "
           "excess before | static | N5 fail-safe | N5 + recert | $/1k static | $/1k fail-safe |"
           " $/1k recert | recert labels (carry-over / full) | N6 kept (0 labels) | N6 excess |"
           " $/1k N6 |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        f = (lambda x: "-" if x is None else f"{x:.2g}")  # noqa: E731
        out.append(
            f"| {r.old} <- {r.new} | {f(r.p_detect)} | {f(r.p_false)} | "
            f"{f(r.p_data)} ({r.flips_data}) | {r.traffic_old:.0%} | "
            f"{r.excess['before swap']:.1%} | {r.excess['static']:.1%} | "
            f"{r.excess['N5 fail-safe']:.1%} | {r.excess['N5 + recert']:.1%} | "
            f"{r.cost['static']:.3f} | {r.cost['N5 fail-safe']:.3f} | {r.cost['N5 + recert']:.3f} |"
            f" {r.labels_carry} / {r.labels_full} ({1 - r.labels_carry / max(1, r.labels_full):.0%}"
            " saved) |"
            f" {', '.join(f for f, v in r.transfer.items() if v[3]) or 'none'} |"
            f" {r.excess.get('N6 transfer', float('nan')):.1%} |"
            f" {r.cost.get('N6 transfer', float('nan')):.3f} |")
    out += ["", "built-in probe: the 16 fixed canaries, real recorded answers; data canary: "
            "the audit items where the executors disagree most (D-083), recorded answers. "
            "probe p: behavioral-change p-value (change "
            "declared at p <= 0.01). static = certificate kept after the swap; fail-safe = "
            "cells of the swapped executor revoked, traffic routed one executor up; recert = "
            "recalibrated on the swapped calibration labels."]
    return "\n".join(out)


def load_probe_runs(db) -> dict[str, list[list[str]]]:
    out: dict[str, list[list[str]]] = {}
    try:
        for comp, ans in db.query("SELECT component, answers FROM probe_runs ORDER BY rowid"):
            out.setdefault(comp, []).append(json.loads(ans))
    except Exception:  # noqa: BLE001 - no probe table in this world
        return {}
    return out


@dataclass
class RecallResult:
    old: str
    new: str
    delivered_window: int  # answers delivered between the last good check and detection
    wrong_window: int  # wrong answers in the window (G-rel loss), before or after the swap
    revoked: int  # answer certificates revoked (cells touching OLD + DAG children)
    caught: int  # wrong answers among the revoked ones
    false_recall: int  # revoked answers that were right
    wrong_after: int  # wrong answers left after recall (= wrong ones that were not revoked)
    children: int  # revoked only because a parent answer was revoked (#3)
    naive_revoked: int  # "revoke everything in the window" baseline
    recall_cost: float  # $ of re-answering


def recall_stream(policy: CalibratedPolicy, val: list[CalPoint], old: str, new: str,
                  strongest: str, steps: int = 3000, t_swap: int = 1000,
                  probe_every: int = 200, p_dep: float = 0.3, seed: int = 11) -> RecallResult:
    """D-106 #1/#3 on REAL answers: a silent swap OLD <- NEW at `t_swap`; behavioural probes
    every `probe_every` queries (data canaries detect every real swap at the first probe after
    it, D-083); answers since the last good probe whose path touches OLD are revoked, plus
    every answer that depends on a revoked one (agent chains: each query depends on a recent
    answer with probability p_dep); revoked answers are re-answered with OLD's cells revoked."""
    import random

    rng = random.Random(seed)
    sval = {p.item_id: p for p in swapped(val, old, new)}
    detect = ((t_swap // probe_every) + 1) * probe_every
    last_good = detect - probe_every
    log = []  # (t, point, touched_old, wrong, parent_index)
    for t in range(min(steps, detect + 1)):
        base = val[rng.randrange(len(val))]
        p = sval[base.item_id] if t >= t_swap else base
        tp = _pick(policy, p)
        if tp is None:
            ex, touched = strongest, False
        else:
            i = tp.route(p.score, p.uncertainty)[0]
            o = simulate(p, tp, entry=i) if tp.verify else None
            ex = o.executor if o else tp.executors[i]
            partners = {AGREE_PARTNERS.get(v) for v in (tp.pairing or {}).values()}
            touched = old in tp.executors[i:] or old in partners
        wrong = int(not p.correct[ex] and p.correct[strongest])
        parent = rng.randrange(max(0, t - 20), t) if t and rng.random() < p_dep else None
        log.append((t, p, touched, wrong, parent))
    window = [r for r in log if r[0] > last_good]
    direct = {r[0] for r in window if r[2]}
    revoked, changed = set(direct), True
    while changed:  # #3: dependency closure over everything delivered so far
        changed = False
        for t, _, _, _, par in log:
            if par is not None and par in revoked and t not in revoked:
                revoked.add(t)
                changed = True
    cost = 0.0
    for t, p, _, _, _ in log:  # a recall re-answers with the strongest executor (reference)
        if t in revoked:
            cost += p.cost[strongest]
    wrong_window = sum(r[3] for r in log if r[0] > last_good)  # same window as revocation
    caught = sum(r[3] for r in log if r[0] in revoked)
    return RecallResult(old, new, len(window), wrong_window, len(revoked), caught,
                        len(revoked) - caught, wrong_window - caught,
                        len(revoked - direct), len(window), cost)
