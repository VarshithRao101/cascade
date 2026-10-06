"""N1 wiring: attach verifier verdicts to calibration points, audit the verifiers on the
audit split, and choose the per-(family, executor) pairing (docs/03 N1, docs/08 §5).

Ablation flags (docs/05):
  n1.pairing=false          fixed pairing from verifiers.yaml for every family
  n1.tier_conditional=false β/φ pooled over executors (PriceCheck-style global leak)
"""

from __future__ import annotations

from collections.abc import Sequence

from certcascade.calibration.audits import VRecord, audit, choose_pairing
from certcascade.calibration.fit import CalPoint
from certcascade.core.ids import now_iso
from certcascade.storage.db import Database


def attach_verdicts(points: Sequence[CalPoint],
                    vm: dict[tuple[str, str], dict[str, tuple[int, float]]]) -> None:
    from certcascade.evalkit.matrix import TB_KEY

    for p in points:
        for ex in p.correct:
            row = vm.get((p.item_id, ex), {})
            p.vpass[ex] = {v: x[0] for v, x in row.items()}
            p.vcost[ex] = {v: x[1] for v, x in row.items()}
        tb = vm.get((p.item_id, TB_KEY))
        if tb:  # D-089 local tie-break vote recorded for this item
            (choice, (_, cost)), = tb.items()
            p.tb, p.tb_known, p.tb_cost = (choice or None), True, cost


def family_of(families: dict[str, list[str]]) -> dict[str, str]:
    return {t: fam for fam, members in families.items() for t in members}


def records(points: Sequence[CalPoint], families: dict[str, list[str]],
            executors: list[str]) -> list[VRecord]:
    fam = family_of(families)
    out: list[VRecord] = []
    for p in points:
        f = fam.get(p.task_type)
        if f is None:
            continue
        for ex in executors:
            for v, passed in p.vpass.get(ex, {}).items():
                out.append(VRecord(f, ex, v, p.score, p.correct[ex], passed,
                                   p.vcost[ex].get(v, 0.0)))
    return out


def pairings_for(audit_pts: Sequence[CalPoint], families: dict[str, list[str]],
                 executors: list[str], epsilon: float, flags, fixed: dict[str, str],
                 exec_family: dict[str, str], verifier_family: dict[str, str]
                 ) -> dict[str, dict[str, str]]:
    """{family: {executor: verifier}}; empty when no verifier labels exist."""
    recs = records(audit_pts, families, executors)
    if not recs:
        return {}
    if not flags.on("n1.pairing"):
        return {f: {e: v for e, v in fixed.items() if e in executors[:-1]} for f in families}
    return choose_pairing(recs, executors, epsilon, exec_family, verifier_family,
                          tier_conditional=flags.on("n1.tier_conditional"))


def save_audits(db: Database, audit_pts: Sequence[CalPoint], families: dict[str, list[str]],
                executors: list[str]) -> int:
    cells = audit(records(audit_pts, families, executors))
    ts = now_iso()
    db.execute("DELETE FROM verifier_audits")
    db.executemany(
        "INSERT INTO verifier_audits VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        [(c.verifier, c.executor, c.band, c.family, c.n_wrong, c.n_wrong_passed, c.n_right,
          c.n_right_failed, c.beta, c.beta_ucb, c.phi, ts) for c in cells.values()])
    return len(cells)


def delivered_executor(tp, item_id: str, task_type: str, score: float, uncertainty: float,
                       correct: dict[str, int], cost: dict[str, float],
                       vm: dict[tuple[str, str], dict[str, tuple[int, float]]]) -> str:
    """Who actually answers this item under the policy (route + N1 verify/escalate).
    Length (N4) certificates must be fitted and evaluated on this executor's answers."""
    from certcascade.calibration.fit import simulate

    cp = CalPoint(item_id, task_type, score, uncertainty, correct, cost)
    attach_verdicts([cp], vm)
    return simulate(cp, tp).executor
