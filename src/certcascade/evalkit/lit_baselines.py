"""Literature baselines re-implemented on the label matrix (D-119), for the paper.

Both are fitted on the calibration split only and replayed exactly like the other methods in
`n1_eval`. They are *style* re-implementations of published selection rules, not the authors'
code:

  RACER-style  risk control layered on an existing learned router (RACER, arXiv:2603.06616):
               the RouteLLM-BERT win-rate score decides cheapest-vs-strongest; thresholds are
               tested conservative -> permissive with fixed-sequence LTT and the exact binomial
               test per family (the same statistics as CASCADE), no verifier.
  CRC          conformal risk control in expectation (RouteNLP arXiv:2604.23577, Conformal
               Cascade arXiv:2607.25018): over the same cut-point candidates as D-lite, pick the
               cheapest with (n R̂ + 1)/(n + 1) <= ε. This bounds E[risk], not P(risk > ε), so
               it is expected to exceed ε far more often than a (1 - δ) certificate.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from certcascade.calibration.bounds import p_value
from certcascade.calibration.fit import CalPoint, candidate_cuts, simulate
from certcascade.calibration.ltt import fixed_sequence
from certcascade.router.policy import TaskPolicy

RACER_GRID = 40  # thresholds at train-score quantiles 0, 1/40, ..., 1


@dataclass
class ScoreRouter:
    """Two-model router: weak if the learned router's strong-win score < tau, else strong."""
    weak: str
    strong: str
    tau: float
    scores: dict[str, float]
    certified: bool = False
    note: str = ""

    @property
    def executors(self) -> list[str]:
        return [self.weak, self.strong]

    def deliver(self, p: CalPoint) -> tuple[str, float]:
        ex = self.weak if self.scores.get(p.item_id, 1.0) < self.tau else self.strong
        return ex, p.cost[ex]


def _excess(p: CalPoint, ex: str, strong: str) -> int:
    return int(not p.correct[ex] and p.correct[strong])


def racer_policy(train: Sequence[CalPoint], cal: Sequence[CalPoint], ladder: list[str],
                 scores: dict[str, float], epsilon: float, delta_family: float) -> ScoreRouter:
    weak, strong = ladder[0], ladder[-1]
    tr = sorted(scores.get(p.item_id, 1.0) for p in train) or [0.0]
    # tau = -inf sends nothing to the weak model (always certifiable); larger tau = cheaper
    taus = [float("-inf")] + [tr[min(len(tr) - 1, round(q * (len(tr) - 1)))]
                              for q in (i / RACER_GRID for i in range(1, RACER_GRID + 1))]
    taus = sorted(set(taus) | {float("inf")})  # inf: everything to the weak model
    n = max(1, len(cal))

    def p_of(tau: float) -> float:
        r = ScoreRouter(weak, strong, tau, scores)
        k = sum(_excess(p, r.deliver(p)[0], strong) for p in cal)
        return p_value(k, n, epsilon)

    res = fixed_sequence(taus, p_of, delta_family)
    tau = max(res.certified) if res.certified else float("-inf")
    return ScoreRouter(weak, strong, tau, scores, certified=bool(res.certified),
                       note=f"RACER-style: {len(res.certified)} of {len(taus)} certified")


def crc_policy(cal: Sequence[CalPoint], fam: str, ladder: list[str], epsilon: float,
               margin: bool = True) -> TaskPolicy:
    """Cheapest cut vector (no verification) whose CRC-adjusted calibration risk <= ε."""
    E = len(ladder)
    strong = ladder[-1]
    tmpl = TaskPolicy(fam, ladder, [0.0] * (E - 1))
    pre = [[(_excess(p, ladder[i], strong), simulate(p, tmpl, i).cost) for i in range(E)]
           for p in cal]
    n = len(cal)
    best: tuple[float, tuple[float, ...]] | None = None
    for cuts in candidate_cuts(E):
        probe = TaskPolicy(fam, ladder, list(cuts), margin=margin)
        entries = [probe.route(p.score, p.uncertainty)[0] for p in cal]
        k = sum(pre[j][i][0] for j, i in enumerate(entries))
        if (k + 1) / (n + 1) > epsilon:
            continue
        cost = sum(pre[j][i][1] for j, i in enumerate(entries))
        if best is None or cost < best[0]:
            best = (cost, cuts)
    cuts = best[1] if best else (0.0,) * (E - 1)
    return TaskPolicy(fam, ladder, list(cuts), margin=margin, epsilon=epsilon,
                      note="CRC (expectation) selection" if best else "CRC: strongest-only")
