"""Verifier blind-spot audits and pairing (N1; docs/08 §5).

On the AUDIT split (disjoint from train and calibration), per (task family, executor e,
verifier v, band b):
    β(e,v,b) = P(pass | answer wrong)      blind spot (false accept)
    φ(e,v,b) = P(fail | answer correct)    false reject
with exact Clopper–Pearson bounds. "Not applicable" counts as fail (it is gated as one).
Correctness here is ABSOLUTE (is the answer right), the standard definition of β and φ.

Pairing v*(family, e), docs/08 §5 with one refinement stated openly:
    R_UCB(e,v) = β_UCB·p / (β_UCB·p + (1-φ_UCB)(1-p)),  p = e's error rate on the audit split
    feasible = {v : R_UCB <= ε, v not from e's model family}
    choose the feasible v that passes the most correct answers (max 1-φ), cheaper on ties
    (within 0.02); if none is feasible, the v with the smallest R_UCB.
Plain "cheapest feasible" would pick a verifier that fails everything (β=0 => R=0), which
is safe but useless; maximizing correct-answer acceptance avoids that. R uses an
independence-style formula, so it is used ONLY to choose; the certificate itself is
end-to-end (calibration/n1.py) and needs no independence assumption.
tier_conditional=False pools β/φ over executors (PriceCheck-style global leak rate).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass

from certcascade.calibration.bounds import clopper_pearson_ucb

AUDIT_ALPHA = 0.05
TIE = 0.02
BANDS = (("easy", 0.0, 10 / 3), ("medium", 10 / 3, 20 / 3), ("hard", 20 / 3, 10.01))


def coarse_band(score: float) -> str:
    """The owner's normal/medium/hard split of the 0-10 score (audit reporting only)."""
    return next(name for name, lo, hi in BANDS if lo <= score < hi)


@dataclass
class VRecord:
    """One verifier verdict on one labeled answer."""
    family: str
    executor: str
    verifier: str
    score: float
    correct: int
    passed: int
    cost: float


@dataclass
class AuditCell:
    family: str
    executor: str  # "*" when pooled over executors
    verifier: str
    band: str  # "all" or a coarse band
    n_wrong: int = 0
    n_wrong_passed: int = 0
    n_right: int = 0
    n_right_failed: int = 0
    cost_sum: float = 0.0

    @property
    def n(self) -> int:
        return self.n_wrong + self.n_right

    @property
    def beta(self) -> float:
        return self.n_wrong_passed / self.n_wrong if self.n_wrong else 0.0

    @property
    def beta_ucb(self) -> float:
        return clopper_pearson_ucb(self.n_wrong_passed, self.n_wrong, AUDIT_ALPHA)

    @property
    def phi(self) -> float:
        return self.n_right_failed / self.n_right if self.n_right else 0.0

    @property
    def phi_ucb(self) -> float:
        return clopper_pearson_ucb(self.n_right_failed, self.n_right, AUDIT_ALPHA)

    @property
    def p_error(self) -> float:
        return self.n_wrong / self.n if self.n else 0.0

    @property
    def mean_cost(self) -> float:
        return self.cost_sum / self.n if self.n else 0.0

    def r_ucb(self) -> float:
        p, b, keep = self.p_error, self.beta_ucb, 1.0 - self.phi_ucb
        den = b * p + keep * (1.0 - p)
        return 1.0 if den <= 0 else b * p / den

    def as_row(self) -> dict:
        d = asdict(self)
        d.update(beta=self.beta, beta_ucb=self.beta_ucb, phi=self.phi, phi_ucb=self.phi_ucb,
                 p_error=self.p_error, r_ucb=self.r_ucb(), mean_cost=self.mean_cost)
        return d


def audit(records: Iterable[VRecord], pooled: bool = False,
          by_band: bool = True) -> dict[tuple[str, str, str, str], AuditCell]:
    """Audit cells keyed (family, executor or '*', verifier, band)."""
    cells: dict[tuple[str, str, str, str], AuditCell] = {}
    for r in records:
        ex = "*" if pooled else r.executor
        bands = ["all", coarse_band(r.score)] if by_band else ["all"]
        for b in bands:
            key = (r.family, ex, r.verifier, b)
            c = cells.get(key) or cells.setdefault(key, AuditCell(r.family, ex, r.verifier, b))
            if r.correct:
                c.n_right += 1
                c.n_right_failed += int(not r.passed)
            else:
                c.n_wrong += 1
                c.n_wrong_passed += int(r.passed)
            c.cost_sum += r.cost
    return cells


def choose_pairing(records: Sequence[VRecord], executors: list[str], epsilon: float,
                   families_of: dict[str, str] | None = None,
                   verifier_family: dict[str, str] | None = None,
                   tier_conditional: bool = True) -> dict[str, dict[str, str]]:
    """{task family: {executor: verifier}} for every executor except the strongest (which
    is never verified: there is nowhere to escalate)."""
    families_of = families_of or {}
    verifier_family = verifier_family or {}
    own = audit(records, pooled=False, by_band=False)
    pooled = audit(records, pooled=True, by_band=False) if not tier_conditional else {}
    out: dict[str, dict[str, str]] = {}
    for fam in sorted({r.family for r in records}):
        out[fam] = {}
        for ex in executors[:-1]:
            options = []
            for v in sorted({r.verifier for r in records if r.family == fam}):
                if verifier_family.get(v) and verifier_family.get(v) == families_of.get(ex):
                    continue  # same model family: correlated misses (N1 pairing rule)
                mine = own.get((fam, ex, v, "all"))
                if mine is None or mine.n == 0:
                    continue
                stats = mine
                if not tier_conditional:
                    g = pooled[(fam, "*", v, "all")]
                    # global β/φ, but this executor's own error rate p
                    stats = AuditCell(fam, ex, v, "all", mine.n_wrong,
                                      round(g.beta * mine.n_wrong), mine.n_right,
                                      round(g.phi * mine.n_right), mine.cost_sum)
                options.append((stats.r_ucb(), 1.0 - stats.phi, stats.mean_cost, v))
            if not options:
                continue
            feasible = [o for o in options if o[0] <= epsilon]
            if feasible:
                top = max(o[1] for o in feasible)
                near = [o for o in feasible if o[1] >= top - TIE]
                out[fam][ex] = min(near, key=lambda o: (o[2], o[3]))[3]
            else:
                out[fam][ex] = min(options, key=lambda o: (o[0], o[2], o[3]))[3]
    return out
