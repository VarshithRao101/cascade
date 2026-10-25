"""Turn a calibrated policy into registry cells (docs/05: the cell is the shared unit).

Semantics (stated honestly): the statistical guarantee is per task FAMILY (the policy as a
whole). Each cell = (task, executor, verifier, band) inherits CERTIFIED from its family's
certificate and stores its own empirical n/k as evidence. A cell is an ENTRY cell: the
traffic the router sends to that executor first, including any verify-and-escalate path
that starts there (N1, P4). The verifier is the one paired with that executor when the
family verifies ("none" otherwise, and always for the strongest executor). Cells carry
dependency fingerprints (executor, verifier, estimator, policy) so N5 revokes exactly the
affected ones. Fail-safe target = the strongest executor's cell for the same task: under
G-rel its excess error is zero by definition, so rerouting there never raises the risk.
"""

from __future__ import annotations

from collections.abc import Sequence

from certcascade.calibration.fit import CalPoint, simulate
from certcascade.core.types import CellKey, CellState
from certcascade.router.policy import CalibratedPolicy, TaskPolicy

NO_VERIFIER = "none"


def _path(tp: TaskPolicy, entry: int) -> list[int]:
    """Executor indices an item entering at `entry` can be answered by."""
    out, i, esc = [entry], entry, 0
    while tp.verifier_for(i) is not None:
        i, esc = tp.step_after_fail(i, esc)
        out.append(i)
    return out


def build_cells(policy: CalibratedPolicy, cal: Sequence[CalPoint],
                fingerprints: dict[str, str]) -> list[CellState]:
    cells: list[CellState] = []
    for task, tp in sorted(policy.tasks.items()):
        if task == "pooled":
            continue  # members get their own cells
        fam = policy.for_task(task) or tp
        pts = [p for p in cal if p.task_type == task]
        strongest = len(tp.executors) - 1
        fs_key = CellKey(task_type=task, executor_id=tp.executors[strongest],
                         verifier_id=NO_VERIFIER, band=tp.band(strongest))
        outcomes = [(p, simulate(p, fam)) for p in pts]
        for i, ex in enumerate(tp.executors):
            vid = fam.verifier_for(i) or NO_VERIFIER
            key = CellKey(task_type=task, executor_id=ex, verifier_id=vid, band=tp.band(i))
            inside = [(p, o) for p, o in outcomes if o.entry == i]
            k = sum(1 for p, o in inside
                    if not p.correct[o.executor] and p.correct[tp.executors[-1]])
            deps = {"estimator": policy.estimator_version, "policy": policy.version}
            if "template" in fingerprints:
                deps["template"] = fingerprints["template"]
            # Every executor and verifier the answer can come from (N1 escalation path).
            for j in _path(fam, i):
                e = tp.executors[j]
                deps[e] = fingerprints.get(e, "?")
                for suffix in ("@meta", "@probe"):
                    if f"{e}{suffix}" in fingerprints:
                        deps[f"{e}{suffix}"] = fingerprints[f"{e}{suffix}"]
                v = fam.verifier_for(j)
                if v:
                    deps[f"verifier:{v}"] = fingerprints.get(f"verifier:{v}", v)
                if fam.tiebreak_after(j):  # D-089: the local voter can pick the answer here
                    deps["tiebreak"] = fingerprints.get("tiebreak", "local")
            # D-121: G-rel is excess error over the CURRENT strongest executor, so every cell's
            # loss depends on it even when no path reaches it (found writing the proof).
            ref = tp.executors[strongest]
            deps[ref] = fingerprints.get(ref, "?")
            for suffix in ("@meta", "@probe"):
                if f"{ref}{suffix}" in fingerprints:
                    deps[f"{ref}{suffix}"] = fingerprints[f"{ref}{suffix}"]
            cells.append(CellState(
                key=key, state="CERTIFIED" if tp.certified else "UNCERTIFIED",
                epsilon=tp.epsilon, delta=tp.delta, n=len(inside), k=k, p_value=tp.p_value,
                threshold=None, epoch=1, deps=deps,
                failsafe_target=None if i == strongest else fs_key.cell_id,
            ))
    return cells
