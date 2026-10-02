"""Break-even gates S3a / S3b (docs/12 §4).

Both gates can only send a query STRAIGHT TO THE STRONGEST executor. Under G-rel that
answer has zero excess error by definition, so a gate can never raise the certified risk;
it only removes orchestration whose expected cost exceeds its expected savings (pointwise
dominance). Per-query SKIPPING of verification is deliberately not done: it would mix
policies outside the end-to-end N1 certificate (the LTT already chooses verify-or-not per
family by cost). Under G-abs the gates are still cost-safe but not loss-neutral.

S3a (pre-estimator, cheap features only): predicted savings of orchestrating this query
     (strong cost - cascade path cost, ridge regression trained on the TRAIN split replay)
     <= estimator overhead + latency value -> bypass to the strongest executor.
S3b (post-estimator): expected cost of the routed verify/escalate path
     E(i) = c_i + vc_i + (1 - pass_i) * E(next)   (strongest: c_strong)
     > c_strong -> go straight to the strongest executor.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field

from certcascade.calibration.fit import CalPoint, simulate
from certcascade.router.policy import TaskPolicy

FEATURES = ("bias", "log_chars", "digit_share", "code", "newlines", "question_marks", "math")
_CODE = re.compile(r"```|\bdef \w+\(|\breturn\b|;\s*$", re.MULTILINE)
_MATH = re.compile(r"\\frac|\\sqrt|\$|\^|\bsolve\b|\bequation\b", re.IGNORECASE)


def cheap_features(text: str) -> list[float]:
    n = max(1, len(text))
    return [1.0, math.log1p(len(text)), sum(c.isdigit() for c in text) / n,
            float(bool(_CODE.search(text))), math.log1p(text.count("\n")),
            float(min(5, text.count("?"))), float(bool(_MATH.search(text)))]


@dataclass
class FamilyStats:
    cost: dict[str, float]  # mean generation cost per executor
    vpass: dict[str, float]  # P(pass) of the paired verifier on that executor's answers
    vcost: dict[str, float]  # mean verifier cost


@dataclass
class BreakEven:
    s3a_coef: list[float] = field(default_factory=list)
    s3a_overhead_usd: float = 0.0
    families: dict[str, FamilyStats] = field(default_factory=dict)
    n_train: int = 0

    def to_meta(self) -> dict:
        return {"s3a_coef": self.s3a_coef, "s3a_overhead_usd": self.s3a_overhead_usd,
                "n_train": self.n_train, "features": list(FEATURES),
                "families": {f: asdict(s) for f, s in self.families.items()}}

    @classmethod
    def from_meta(cls, d: dict | None) -> BreakEven | None:
        if not d:
            return None
        return cls(d["s3a_coef"], d["s3a_overhead_usd"],
                   {f: FamilyStats(**s) for f, s in d["families"].items()}, d.get("n_train", 0))

    # ------------------------------------------------------------- decisions
    def s3a_savings(self, text: str) -> float | None:
        if not self.s3a_coef:
            return None
        return sum(c * x for c, x in zip(self.s3a_coef, cheap_features(text), strict=True))

    def s3a_bypass(self, text: str) -> tuple[bool, float | None]:
        sav = self.s3a_savings(text)
        return (sav is not None and sav <= self.s3a_overhead_usd), sav

    def path_cost(self, tp: TaskPolicy, family: str, idx: int, esc: int = 0) -> float | None:
        st = self.families.get(family)
        if st is None:
            return None
        ex = tp.executors[idx]
        c = st.cost.get(ex, 0.0)
        vid = tp.verifier_for(idx)
        if vid is None:
            return c
        nxt = self.path_cost(tp, family, tp.next_on_fail(idx, esc), esc + 1)
        return c + st.vcost.get(ex, 0.0) + (1.0 - st.vpass.get(ex, 0.0)) * (nxt or 0.0)

    def s3b_strongest(self, tp: TaskPolicy, family: str, idx: int) -> tuple[bool, float, float]:
        """(go straight to strongest?, expected routed-path cost, strongest cost)."""
        st = self.families.get(family)
        e = self.path_cost(tp, family, idx)
        if st is None or e is None:
            return False, 0.0, 0.0
        strong = st.cost.get(tp.executors[-1], 0.0)
        return e > strong, e, strong


def _ridge(x: list[list[float]], y: list[float], lam: float = 1.0) -> list[float]:
    import numpy as np

    a = np.asarray(x)
    b = np.asarray(y)
    reg = lam * np.eye(a.shape[1])
    reg[0, 0] = 0.0  # no penalty on the bias
    return [float(v) for v in np.linalg.solve(a.T @ a + reg, a.T @ b)]


def fit_breakeven(train: Sequence[CalPoint], cal: Sequence[CalPoint], texts: dict[str, str],
                  policies: dict[str, TaskPolicy], family_of: dict[str, str],
                  overhead_usd: float) -> BreakEven:
    """S3a regression on TRAIN; S3b family stats on CALIBRATION (both outside any test)."""
    xs, ys = [], []
    for p in train:
        tp = policies.get(p.task_type)
        if tp is None or p.item_id not in texts:
            continue
        o = simulate(p, tp)
        xs.append(cheap_features(texts[p.item_id]))
        ys.append(p.cost[tp.executors[-1]] - o.cost)
    be = BreakEven(_ridge(xs, ys) if len(xs) >= 20 else [], overhead_usd, n_train=len(xs))
    by_fam: dict[str, list[CalPoint]] = {}
    for p in cal:
        f = family_of.get(p.task_type)
        if f:
            by_fam.setdefault(f, []).append(p)
    for fam, pts in by_fam.items():
        tp = policies.get(pts[0].task_type)
        if tp is None:
            continue
        n = len(pts)
        cost = {e: sum(p.cost[e] for p in pts) / n for e in tp.executors}
        vpass, vcost = {}, {}
        for e, vid in tp.pairing.items():
            vpass[e] = sum(p.vpass.get(e, {}).get(vid, 0) for p in pts) / n
            vcost[e] = sum(p.vcost.get(e, {}).get(vid, 0.0) for p in pts) / n
        be.families[fam] = FamilyStats(cost, vpass, vcost)
    return be
