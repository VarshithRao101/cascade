"""N4: risk-controlled brevity (docs/03 N4, docs/08 §8).

The estimator predicts a needed length class L̂. The delivered class is shift(L̂, o) for a
per-family offset o. Loss for one item (excess omission vs the detailed answer of the SAME
executor):   ℓ = 1[answer at delivered class wrong/incomplete AND answer at L3 correct].
Offsets are tested conservative -> permissive in a FIXED a-priori order (+3 ... -2; +3
always delivers L3, so its loss is 0); fixed-sequence LTT at δ/families with the exact
binomial test; the most permissive certified offset is chosen.
Combined with routing (G-rel ≤ ε at δ), the delivered answer's excess error vs strong-L3
is ≤ ε + ε_len with probability ≥ 1 − (δ + δ_len) (union bound).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass

from certcascade.calibration.bounds import p_value
from certcascade.calibration.ltt import fixed_sequence, split_delta
from certcascade.concise.length_policy import CLASSES, index

OFFSETS = (3, 2, 1, 0, -1, -2)  # conservative -> permissive (fixed, data-independent)


@dataclass
class LengthPoint:
    item_id: str
    family: str
    predicted: str  # L̂ from the estimator
    correct: dict[str, int]  # length class -> graded correct/complete
    tokens: dict[str, int]  # length class -> output tokens


@dataclass
class LengthPolicy:
    family: str
    offset: int
    certified: bool
    epsilon: float
    delta: float
    n: int
    k: int
    p_value: float
    note: str = ""

    def deliver(self, predicted: str) -> str:
        return CLASSES[min(3, max(0, index(predicted) + self.offset))]


def length_loss(p: LengthPoint, delivered: str) -> int:
    return int(not p.correct[delivered] and p.correct["L3"] == 1)


def _k(points: Sequence[LengthPoint], offset: int) -> int:
    return sum(length_loss(p, CLASSES[min(3, max(0, index(p.predicted) + offset))])
               for p in points)


def fit_family(points: Sequence[LengthPoint], family: str, epsilon: float,
               delta_family: float) -> LengthPolicy:
    n = len(points)
    res = fixed_sequence(OFFSETS, lambda o: p_value(_k(points, o), n, epsilon), delta_family)
    if res.certified:
        o = res.certified[-1]  # most permissive certified offset
        k = _k(points, o)
        return LengthPolicy(family, o, True, epsilon, delta_family, n, k, p_value(k, n, epsilon),
                            f"offsets certified: {list(res.certified)}")
    return LengthPolicy(family, 3, False, epsilon, delta_family, n, 0, 1.0,
                        "nothing certified (too few points); always L3")


def fit_length(points: Sequence[LengthPoint], epsilon: float, delta: float,
               families: dict[str, list[str]] | None = None) -> dict[str, LengthPolicy]:
    """`families` maps family -> member task types (reuse the routing families)."""
    fams = families or {f: [f] for f in sorted({p.family for p in points})}
    d_fam = split_delta(delta, len(fams))
    out: dict[str, LengthPolicy] = {}
    for fam, members in fams.items():
        pts = [p for p in points if p.family in members]
        pol = fit_family(pts, fam, epsilon, d_fam)
        out[fam] = pol
        for m in members:
            if m != fam:
                out[m] = pol
    return out


def to_dict(pols: dict[str, LengthPolicy]) -> dict:
    return {k: asdict(v) for k, v in pols.items()}


def from_dict(d: dict) -> dict[str, LengthPolicy]:
    return {k: LengthPolicy(**v) for k, v in d.items()}
