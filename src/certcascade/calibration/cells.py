"""Turn a calibrated policy into registry cells (docs/05: the cell is the shared unit).

P2 semantics (stated honestly): the statistical guarantee is per task FAMILY (the policy
as a whole). Each cell = (task, executor, verifier, band) inherits CERTIFIED from its
family's certificate and stores its own empirical n/k as evidence. Cells carry dependency
fingerprints (executor, estimator, policy) so N5 can revoke exactly the affected ones.
Fail-safe target = the strongest executor's cell for the same task: under G-rel its excess
error is zero by definition, so rerouting there can never raise the certified risk.
P4 adds the verifier dimension; until then verifier_id = "none".
"""

from __future__ import annotations

from collections.abc import Sequence

from certcascade.calibration.fit import CalPoint
from certcascade.core.types import CellKey, CellState
from certcascade.router.policy import CalibratedPolicy

NO_VERIFIER = "none"


def build_cells(policy: CalibratedPolicy, cal: Sequence[CalPoint],
                fingerprints: dict[str, str]) -> list[CellState]:
    cells: list[CellState] = []
    for task, tp in sorted(policy.tasks.items()):
        if task == "pooled":
            continue  # members get their own cells
        pts = [p for p in cal if p.task_type == task]
        strongest = len(tp.executors) - 1
        fs_key = CellKey(task_type=task, executor_id=tp.executors[strongest],
                         verifier_id=NO_VERIFIER, band=tp.band(strongest))
        for i, ex in enumerate(tp.executors):
            key = CellKey(task_type=task, executor_id=ex, verifier_id=NO_VERIFIER,
                          band=tp.band(i))
            inside = [p for p in pts if tp.route(p.score, p.uncertainty)[0] == i]
            k = sum(1 for p in inside if not p.correct[ex] and p.correct[tp.executors[-1]])
            cells.append(CellState(
                key=key, state="CERTIFIED" if tp.certified else "UNCERTIFIED",
                epsilon=tp.epsilon, delta=tp.delta, n=len(inside), k=k, p_value=tp.p_value,
                threshold=None, epoch=1,
                deps={ex: fingerprints.get(ex, "?"), "estimator": policy.estimator_version,
                      "policy": policy.version},
                failsafe_target=None if i == strongest else fs_key.cell_id,
            ))
    return cells
