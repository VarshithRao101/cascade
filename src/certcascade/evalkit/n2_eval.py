"""N2 wiring + X-N2 evaluation (P5).

`fit_session_policy` runs inside `cascade calibrate`: it builds sessions from the train and
calibration splits and certifies the hysteresis parameters (calibration/session_fit.py).
Sessions are SYNTHETIC groupings of single-turn benchmark items with correlated difficulty
until real multi-turn data (CoQA, Multi-IF) is labeled; drift needs a measured switch
matrix (policy.session_drift_*), otherwise N2 is not calibrated.

X-N2 compares on validation sessions: strong-only, pinned (never switch), threshold-only
(per-turn routing, γ = 0), and N2 (calibrated α, γ). Metrics: mean session loss (G-rel),
share of turns with excess error, switches per session, cost per session vs strong-only.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from certcascade.calibration.fit import CalPoint
from certcascade.calibration.session_fit import (
    Session,
    SessionPolicy,
    SessionWorld,
    calibrate_sessions,
    evaluate_params,
)
from certcascade.config.schema import CascadeConfig
from certcascade.evalkit.estimate import OUT_TOKENS_ASSUMED
from certcascade.evalkit.matrix import LabeledItem
from certcascade.router.policy import CalibratedPolicy, TaskPolicy
from certcascade.router.session import SessionParams


def world_from(cfg: CascadeConfig, executors: list[str]) -> SessionWorld | None:
    pol = cfg.policy
    if pol.session_drift_down is None or pol.session_drift_up is None:
        return None
    pr = cfg.prices.models
    return SessionWorld({e: pr[e].input_per_mtok / 1e6 for e in executors},
                        {e: pr[e].cached_input_per_mtok / 1e6 for e in executors}, executors,
                        pol.session_drift_down, pol.session_drift_up,
                        measured=pol.session_drift_source.lower() != "synthetic")


def history_tokens(items: list[LabeledItem]) -> dict[str, int]:
    """Tokens one turn adds to the history: question (chars/4) + an assumed answer length."""
    return {x.item.id: len(x.item.question) // 4 + OUT_TOKENS_ASSUMED.get(x.task_type, 200)
            for x in items}


def task_policies(policy: CalibratedPolicy, points: list[CalPoint]) -> dict[str, TaskPolicy]:
    out = {}
    for t in {p.task_type for p in points}:
        tp = policy.for_task(t)
        if tp is not None:
            out[t] = tp
    return out


def make_sessions(points: list[CalPoint], tokens: dict[str, int], seed: int,
                  tag: str) -> list[Session]:
    from certcascade.calibration.session_fit import build_sessions

    return build_sessions(points, tokens, seed, tag=tag)


def fit_session_policy(cfg: CascadeConfig, policy: CalibratedPolicy, flags,
                       train_pts: list[CalPoint], cal_pts: list[CalPoint],
                       tokens: dict[str, int], executors: list[str], epsilon: float
                       ) -> SessionPolicy | None:
    world = world_from(cfg, executors)
    if world is None:
        return None
    pols = task_policies(policy, train_pts + cal_pts)
    tr = make_sessions([p for p in train_pts if p.task_type in pols], tokens, 1, "tr")
    ca = make_sessions([p for p in cal_pts if p.task_type in pols], tokens, 2, "ca")
    return calibrate_sessions(tr, ca, pols, world, epsilon, cfg.policy.session_delta,
                              hysteresis=flags.on("n2.hysteresis"))


@dataclass
class N2Row:
    method: str
    sessions: int
    mean_loss: float
    turn_excess: float
    switches: float
    cost_ratio: float


@dataclass
class N2Report:
    epsilon: float
    delta: float
    session_policy: dict
    rows: list[N2Row]
    resplits: int = 0
    raw: dict[str, int] = field(default_factory=dict)
    loss: dict[str, list[float]] = field(default_factory=dict)
    cost: dict[str, list[float]] = field(default_factory=dict)


def _strong_policies(pols: dict[str, TaskPolicy]) -> dict[str, TaskPolicy]:
    return {t: TaskPolicy(t, tp.executors, [0.0] * (len(tp.executors) - 1), margin=False)
            for t, tp in pols.items()}


def _rows(sessions: list[Session], pols, world, methods) -> list[N2Row]:
    base_l, base_c, _ = evaluate_params(sessions, _strong_policies(pols), SessionParams(), world)
    out = []
    for name, (pp, params) in methods.items():
        losses, cost, sw = evaluate_params(sessions, pp, params, world)
        turns = sum(len(s.turns) for s in sessions)
        excess = sum(lo * len(s.turns) for lo, s in zip(losses, sessions, strict=True))
        out.append(N2Row(name, len(sessions), sum(losses) / max(1, len(losses)),
                         excess / max(1, turns), sw, cost / base_c if base_c else 1.0))
    return out


def evaluate_n2(cfg: CascadeConfig, policy: CalibratedPolicy, flags,
                train_pts: list[CalPoint], cal_pts: list[CalPoint], val_pts: list[CalPoint],
                tokens: dict[str, int], executors: list[str], epsilon: float,
                resplits: int = 20, seed: int = 20261002) -> N2Report:
    world = world_from(cfg, executors)
    if world is None:
        raise RuntimeError("no handoff drift configured (policy.session_drift_*): N2 cannot "
                           "be evaluated until a switch matrix is measured")
    pols = task_policies(policy, train_pts + cal_pts + val_pts)
    keep = lambda pts: [p for p in pts if p.task_type in pols]  # noqa: E731
    tr = make_sessions(keep(train_pts), tokens, 1, "tr")
    ca = make_sessions(keep(cal_pts), tokens, 2, "ca")
    va = make_sessions(keep(val_pts), tokens, 3, "va")
    delta = cfg.policy.session_delta
    sp = calibrate_sessions(tr, ca, pols, world, epsilon, delta, flags.on("n2.hysteresis"))
    strong = _strong_policies(pols)

    def methods(spol: SessionPolicy):
        return {"strong-only": (strong, SessionParams()),
                "pinned": (pols, SessionParams(pinned=True)),
                "threshold-only": (pols, SessionParams()),
                "N2": (pols, spol.params)}

    rep = N2Report(epsilon, delta, sp.to_meta(), _rows(va, pols, world, methods(sp)),
                   resplits=resplits)
    pool = ca + va
    rng = random.Random(seed)
    for _ in range(resplits):
        sh = pool[:]
        rng.shuffle(sh)
        c2, t2 = sh[:len(ca)], sh[len(ca):]
        sp2 = calibrate_sessions(tr, c2, pols, world, epsilon, delta,
                                 flags.on("n2.hysteresis"))
        for r in _rows(t2, pols, world, methods(sp2)):
            rep.raw[r.method] = rep.raw.get(r.method, 0) + int(r.mean_loss > epsilon)
            rep.loss.setdefault(r.method, []).append(r.mean_loss)
            rep.cost.setdefault(r.method, []).append(r.cost_ratio)
    return rep


def format_n2(rep: N2Report) -> str:
    med = lambda v: sorted(v)[len(v) // 2]  # noqa: E731
    sp = rep.session_policy
    lines = [f"X-N2 on validation sessions (eps={rep.epsilon}, delta_session={rep.delta}; "
             f"G-rel; sessions and drift are SYNTHETIC={not sp['drift']['measured']})",
             f"N2 parameters: alpha={sp['alpha']} gamma_up={sp['gamma_up']} "
             f"gamma_down={sp['gamma_down']} pinned={sp['pinned']} "
             f"certified={sp['certified']} (n={sp['n']} sessions, mean loss "
             f"{sp['mean_loss']:.3f}, p={sp['p_value']:.4f}; {sp['note']})",
             "| Method | sessions | mean session loss | turns with excess | switches/session | "
             "cost vs strong |", "|---|---|---|---|---|---|"]
    for r in rep.rows:
        lines.append(f"| {r.method} | {r.sessions} | {r.mean_loss:.3f} | {r.turn_excess:.1%} | "
                     f"{r.switches:.2f} | {r.cost_ratio:.2f} |")
    lines += ["", f"Re-splits ({rep.resplits}) of calibration+validation sessions: raw "
              "exceedances of eps by the held-out mean session loss; median loss; median cost",
              "| Method | raw exceedances | median loss | median cost vs strong |",
              "|---|---|---|---|"]
    for m in rep.raw:
        lines.append(f"| {m} | {rep.raw[m]} | {med(rep.loss[m]):.3f} | {med(rep.cost[m]):.2f} |")
    return "\n".join(lines)
