"""Cost-accuracy frontier: RouteLLM-bert threshold sweep vs CASCADE (N1) at several epsilons
(D-084). A single tuned point is not a fair comparison: a router's threshold picked with a
"within 1 point of strong-only" rule can collapse to cheapest-only (it did on our data).

  RouteLLM-bert   2-model router (cheapest vs strongest), every threshold quantile on the
                  validation split; no guarantee: its error at a point is whatever it is.
  CASCADE N1      calibrated on the calibration split at each epsilon (fixed-sequence
                  certificate, tier-conditional verifier pairing), replayed on validation.
For every point: accuracy, G-rel excess (wrong while the strongest is right), $/1k, and for
CASCADE whether the realized excess stayed within its epsilon. Comparisons are at matched
cost (the router point with the closest cost below CASCADE's).
"""

from __future__ import annotations

from dataclasses import dataclass

from certcascade.calibration.fit import CalPoint, calibrate, families_for, simulate
from certcascade.calibration.n1 import pairings_for
from certcascade.core.flags import Flags


@dataclass
class Point:
    method: str
    knob: str
    acc: float
    excess: float
    usd_per_1k: float
    within_eps: bool | None = None


def _deliver(p: CalPoint, policy, strongest: str) -> tuple[str, float]:
    tp = policy.for_task(p.task_type)
    if tp is None:
        return strongest, p.cost[strongest]
    if tp.verify:
        o = simulate(p, tp)
        return o.executor, o.cost
    ex = tp.executors[tp.route(p.score, p.uncertainty)[0]]
    return ex, p.cost[ex]


def _score(val: list[CalPoint], choice, strongest: str, cost_of) -> tuple[float, float, float]:
    acc = exc = cost = 0.0
    for p in val:
        ex = choice(p)
        acc += p.correct[ex]
        exc += int(not p.correct[ex] and p.correct[strongest])
        cost += cost_of(p, ex)
    n = max(1, len(val))
    return acc / n, exc / n, cost / n * 1000


def routellm_curve(val: list[CalPoint], scores: dict[str, float], weak: str,
                   strong: str, steps: int = 10) -> list[Point]:
    vals = sorted(scores.get(p.item_id, 0.0) for p in val)
    out = []
    for k in range(steps + 1):
        q = k / steps  # share of traffic sent to the weak model
        tau = vals[min(len(vals) - 1, int(q * len(vals)))] if q < 1 else float("inf")
        if q == 0:
            tau = float("-inf")

        def choice(p, t=tau):
            return strong if scores.get(p.item_id, 0.0) >= t else weak

        a, e, c = _score(val, choice, strong, lambda p, ex: p.cost[ex])
        out.append(Point("RouteLLM-bert", f"{q:.0%} to cheapest", a, e, c))
    return out


def cascade_curve(train: list[CalPoint], cal: list[CalPoint], val: list[CalPoint],
                  aud: list[CalPoint], executors: list[str], cfg, estimator_version: str,
                  epsilons=(0.01, 0.02, 0.05, 0.10, 0.15), delta: float = 0.10) -> list[Point]:
    from certcascade.verifiers import verifier_family

    strongest = executors[-1]
    families = families_for(cal)
    exec_family = {sm.id: sm.family for _, sm in cfg.models.all_submodels()}
    ver_family = {v.id: verifier_family(cfg, v.id) for v in cfg.verifiers.verifiers}
    flags = Flags({"n1.pairing": True, "n1.tier_conditional": True})
    out = []
    for eps in epsilons:
        pair = pairings_for(aud, families, executors, eps, flags, cfg.verifiers.pairing,
                            exec_family, ver_family)
        pol = calibrate(train, cal, executors, eps, delta, "G-rel", True, 100,
                        estimator_version, pair, cfg.policy.max_escalations)
        a, e, c = _score(val, lambda p, pl=pol: _deliver(p, pl, strongest)[0], strongest,
                         lambda p, ex, pl=pol: _deliver(p, pl, strongest)[1])
        out.append(Point("CASCADE N1", f"eps={eps:g}", a, e, c, within_eps=e <= eps))
    return out


def format_pareto(router: list[Point], cascade: list[Point], n: int) -> str:
    lines = [f"Cost-accuracy frontier on the validation split (n={n}; D-084)", "",
             "| Method | Setting | Accuracy | Excess vs strong | $/1k | Within its epsilon |",
             "|---|---|---|---|---|---|"]
    for p in router + cascade:
        w = "-" if p.within_eps is None else ("yes" if p.within_eps else "NO")
        lines.append(f"| {p.method} | {p.knob} | {p.acc:.1%} | {p.excess:.1%} | "
                     f"{p.usd_per_1k:.3f} | {w} |")
    lines += ["", "Matched-cost comparison (router point with the closest cost at or below "
              "CASCADE's):", "",
              "| CASCADE setting | CASCADE acc | $/1k | RouteLLM at <= that cost | RouteLLM acc |"
              " Accuracy gain |", "|---|---|---|---|---|---|"]
    for c in cascade:
        cheaper = [r for r in router if r.usd_per_1k <= c.usd_per_1k + 1e-9]
        if not cheaper:
            continue
        r = max(cheaper, key=lambda x: x.usd_per_1k)
        lines.append(f"| {c.knob} | {c.acc:.1%} | {c.usd_per_1k:.3f} | {r.knob} "
                     f"(${r.usd_per_1k:.3f}) | {r.acc:.1%} | {c.acc - r.acc:+.1%} |")
    return "\n".join(lines)
