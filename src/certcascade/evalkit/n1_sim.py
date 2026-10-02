"""Controlled N1 simulation (docs/08 checklist: "a composed-independence bound fails under
correlation"). Fully SYNTHETIC; it tests the statistics, not any model.

World (one task family, three executors cheap -> strong, relative costs 1 / 5 / 25):
  latent difficulty d ~ U(0, 1); the estimator sees s = 10 d + N(0, 1) (clipped to 0..10)
  P(wrong | e, d) = a_e + b_e d       small .05+.60d, mid .03+.30d, strong .02+.08d
  one verifier v paired with small and mid:
      P(pass | wrong, e, d) = β_e(d) = clip(β0_e (1 + ρ (2d - 1)), 0, 1),  β0 small .10, mid .30
      P(fail | correct) = φ = .05
  ρ is the CORRELATION knob: at ρ > 0 the verifier misses most on the hard items, which are
  exactly where errors happen. Tier conditionality is built in (β0 differs by generator).
Per seed: draw train / audit / calibration splits and a large test set (population proxy),
fit global-beta (pooled β_UCB, composed risk <= ε) and N1 (end-to-end LTT), and record the
TRUE excess risk on the test set and the cost relative to strong-only.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from certcascade.calibration.audits import AuditCell, audit
from certcascade.calibration.fit import CalPoint, calibrate
from certcascade.calibration.n1 import records
from certcascade.evalkit.n1_eval import global_beta_policy, replay

EX = ["sim-small", "sim-mid", "sim-strong"]
COST = {"sim-small": 1.0, "sim-mid": 5.0, "sim-strong": 25.0}
ERR = {"sim-small": (0.05, 0.60), "sim-mid": (0.03, 0.30), "sim-strong": (0.02, 0.08)}
BETA0 = {"sim-small": 0.10, "sim-mid": 0.30}
PHI = 0.05
V = "sim-check"
PAIRING = {"sim-small": V, "sim-mid": V}


def draw(rng: random.Random, n: int, rho: float, tag: str) -> list[CalPoint]:
    out = []
    for i in range(n):
        d = rng.random()
        s = min(10.0, max(0.0, 10 * d + rng.gauss(0, 1)))
        correct, vpass, vcost = {}, {}, {}
        for e in EX:
            a, b = ERR[e]
            correct[e] = int(rng.random() >= a + b * d)
            if e in BETA0:
                beta = min(1.0, max(0.0, BETA0[e] * (1 + rho * (2 * d - 1))))
                passed = rng.random() < (beta if not correct[e] else 1 - PHI)
                vpass[e], vcost[e] = {V: int(passed)}, {V: 0.05}
        out.append(CalPoint(f"{tag}{i}", "sim", s, 0.5, correct, dict(COST), vpass, vcost))
    return out


@dataclass
class SimRow:
    rho: float
    method: str
    seeds: int
    violations: int = 0  # true (test-set) excess risk > ε
    excess: list[float] = field(default_factory=list)
    cost_ratio: list[float] = field(default_factory=list)


def run_sim(rhos=(0.0, 0.5, 1.0), seeds: int = 20, epsilon: float = 0.05, delta: float = 0.10,
            n_train: int = 2000, n_audit: int = 1000, n_cal: int = 1000,
            n_test: int = 20000, max_esc: int = 2) -> list[SimRow]:
    rows: list[SimRow] = []
    for rho in rhos:
        res = {m: SimRow(rho, m, seeds) for m in ("global-beta", "N1")}
        for seed in range(seeds):
            rng = random.Random(1000 * seed + int(rho * 100))
            train, aud = draw(rng, n_train, rho, "tr"), draw(rng, n_audit, rho, "au")
            cal, test = draw(rng, n_cal, rho, "ca"), draw(rng, n_test, rho, "te")
            fams = {"sim": ["sim"]}
            pooled: AuditCell = audit(records(aud, fams, EX), pooled=True,
                                      by_band=False)[("sim", "*", V, "all")]
            gb = global_beta_policy(cal, "sim", EX, PAIRING, {V: pooled.beta_ucb},
                                    {V: pooled.phi}, epsilon, max_esc)
            n1 = calibrate(train, cal, EX, epsilon, delta, pairings={"sim": PAIRING},
                           max_escalations=max_esc).tasks["sim"]
            strong_cost = replay(test, lambda p: None, EX, "A").usd_per_1k
            for m, pol in (("global-beta", gb), ("N1", n1)):
                r = replay(test, lambda p, pol=pol: pol, EX, m)
                res[m].violations += r.excess > epsilon
                res[m].excess.append(r.excess)
                res[m].cost_ratio.append(r.usd_per_1k / strong_cost)
        rows += list(res.values())
    return rows


def format_sim(rows: list[SimRow], epsilon: float = 0.05, delta: float = 0.10) -> str:
    med = lambda v: sorted(v)[len(v) // 2]  # noqa: E731
    lines = [f"N1 controlled simulation (SYNTHETIC; eps={epsilon}, delta={delta}; true risk on "
             "a large test set per seed)",
             "| rho (miss/error correlation) | method | seeds | true-risk violations | "
             "median excess | max excess | median cost vs strong |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r.rho} | {r.method} | {r.seeds} | {r.violations} "
                     f"({r.violations / r.seeds:.0%}) | {med(r.excess):.3f} | "
                     f"{max(r.excess):.3f} | {med(r.cost_ratio):.2f} |")
    lines.append(f"A valid method violates in at most delta = {delta:.0%} of seeds "
                 "(up to sampling noise in the count).")
    return "\n".join(lines)
