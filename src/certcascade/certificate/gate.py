"""N5 gated self-improvement (docs/03 N5 mechanism 7, docs/08 §7; experiment E5).

A proposed router update (new cut points, verification mode, ...) is applied only if, for
EVERY affected family, the proposed policy passes the exact binomial certificate test on
held-out data that played no part in producing the proposal (validation split, or replayed
data with carry-over). One test per family at δ_family (Bonferroni over families), so each
accepted family is certified with the same (ε, δ) as a fresh calibration. Families are
independent certificates, so the update is applied per family: certified families take the
proposal, the others are rolled back and keep their old certified policy (`merge`).
Held-out sets are small, so the gate is conservative: a rejection means "not enough fresh
evidence", not "unsafe" (on mocks even the unchanged policy fails it for small families).
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import dataclass, field

from certcascade.calibration.bounds import p_value
from certcascade.calibration.fit import CalPoint, evaluate_policy
from certcascade.calibration.ltt import split_delta
from certcascade.router.policy import CalibratedPolicy


@dataclass
class GateResult:
    accepted: bool  # every family certified
    families: dict[str, dict] = field(default_factory=dict)
    reason: str = ""

    @property
    def accepted_families(self) -> list[str]:
        return sorted(f for f, r in self.families.items() if r["certified"])


def merge(old: CalibratedPolicy, proposed: CalibratedPolicy, res: GateResult
          ) -> CalibratedPolicy:
    """Proposed policy for certified families, the old policy (rolled back) elsewhere."""
    out = copy.deepcopy(old)
    ok = set(res.accepted_families)
    for name, tp in proposed.tasks.items():
        fam = tp.pooled_into or name
        if fam in ok:
            out.tasks[name] = copy.deepcopy(tp)
    out.meta["gated_update"] = {"accepted": sorted(ok), "from": old.version}
    return out


def propose_shift(policy: CalibratedPolicy, shift: float) -> CalibratedPolicy:
    """A simple 'more aggressive' proposal (E5): move every cut point up by `shift`, so more
    traffic stays on cheaper executors. Stands in for a bandit / learned router update."""
    new = copy.deepcopy(policy)
    for tp in new.tasks.values():
        tp.cuts = [min(10.0, c + shift) for c in tp.cuts]
        tp.certified = False
        tp.note = f"proposed: cuts shifted by {shift:+.2f}"
    return new


def gate_update(proposed: CalibratedPolicy, held_out: Sequence[CalPoint]) -> GateResult:
    eps, delta = proposed.meta["epsilon"], proposed.meta["delta"]
    fams = {f: m for f, m in proposed.meta["families"].items()}
    d_fam = split_delta(delta, len(fams))
    res = GateResult(True)
    for fam, members in fams.items():
        tp = proposed.tasks[fam]
        pts = [p for p in held_out if p.task_type in members]
        if not pts:
            res.families[fam] = {"n": 0, "certified": False}
            res.accepted = False
            continue
        k, cost, _ = evaluate_policy(pts, tp)
        pv = p_value(k, len(pts), eps)
        ok = pv <= d_fam
        res.families[fam] = {"n": len(pts), "k": k, "p_value": pv, "certified": ok,
                             "mean_cost": cost, "cuts": list(tp.cuts)}
        res.accepted &= ok
        if ok:
            tp.certified, tp.n, tp.k, tp.p_value = True, len(pts), k, pv
            tp.delta = d_fam
    failed = [f for f, r in res.families.items() if not r["certified"]]
    res.reason = "all families certified on held-out data" if res.accepted else \
        f"rolled back: not certified for {failed}"
    return res
