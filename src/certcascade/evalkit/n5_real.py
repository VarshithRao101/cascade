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

from certcascade.calibration.fit import CalPoint, calibrate, simulate
from certcascade.certificate.fingerprint import behavior_pvalue
from certcascade.certificate.recert import equivalent
from certcascade.router.policy import CalibratedPolicy, TaskPolicy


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
    r.labels_carry = sum(
        1 for p in cal
        if not equivalent(items[p.item_id], texts.get((p.item_id, old), ""),
                          texts.get((p.item_id, new), "")))
    return r


def format_swaps(rows: list[SwapResult], eps: float) -> str:
    out = ["N5 on REAL model outputs: silent swaps replayed from the label matrix "
           f"(eps={eps}; G-rel excess on the validation split; no new model calls)", "",
           "| Swap (old <- new) | built-in probe p (swap) | built-in probe p (no swap) | "
           "data-canary p (flips) | traffic on old | "
           "excess before | static | N5 fail-safe | N5 + recert | $/1k static | $/1k fail-safe |"
           " $/1k recert | recert labels (carry-over / full) |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        f = (lambda x: "-" if x is None else f"{x:.2g}")  # noqa: E731
        out.append(
            f"| {r.old} <- {r.new} | {f(r.p_detect)} | {f(r.p_false)} | "
            f"{f(r.p_data)} ({r.flips_data}) | {r.traffic_old:.0%} | "
            f"{r.excess['before swap']:.1%} | {r.excess['static']:.1%} | "
            f"{r.excess['N5 fail-safe']:.1%} | {r.excess['N5 + recert']:.1%} | "
            f"{r.cost['static']:.3f} | {r.cost['N5 fail-safe']:.3f} | {r.cost['N5 + recert']:.3f} |"
            f" {r.labels_carry} / {r.labels_full} ({1 - r.labels_carry / max(1, r.labels_full):.0%}"
            " saved) |")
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
