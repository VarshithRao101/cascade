"""Score -> executor routing with calibrated cut points (docs/06 S5, docs/08 §4, §9).

Executors are ordered cheap -> strong (tiers and the sub-tier models inside them, e.g.
T1a, T1b, T2a, T3a). For E executors there are E-1 non-decreasing cut points:
    s < c[0] -> executor 0;  c[j-1] <= s < c[j] -> executor j;  s >= c[-1] -> executor E-1.
This is the owner's "decimal score picks the model" idea; the cut points are calibrated,
never hand-set. Margin rule: if the next cut point above s is closer than u, go up one.
"""

from __future__ import annotations

import bisect
import json
from dataclasses import asdict, dataclass, field

from certcascade.core.ids import sha


@dataclass
class TaskPolicy:
    task_type: str
    executors: list[str]
    cuts: list[float]
    margin: bool = True
    certified: bool = False
    epsilon: float = 0.0
    delta: float = 0.0
    guarantee: str = "G-rel"
    n: int = 0
    k: int = 0
    p_value: float = 1.0
    headroom: int = 0  # D-102: reserved slack r used at certification (N6)
    pooled_into: str | None = None
    note: str = ""
    # N1 (P4): verify-and-escalate. With verify on, executor e's answer is checked by
    # pairing[e]; pass -> deliver, fail -> escalate (next_on_fail). The strongest executor
    # is never verified. The certificate covers this whole pipeline end to end.
    verify: bool = False
    pairing: dict[str, str] = field(default_factory=dict)
    max_escalations: int = 2
    # D-086: [e, p] pairs where e is checked by agreement with p AND p by agreement with e.
    # After e fails, p's check compares the same two answers and must fail too: skip p.
    redundant: list[list[str]] = field(default_factory=list)
    # D-089: after a failed symmetric agreement check ([e, p] in `redundant`), a free local
    # model votes; if it agrees with exactly one of the two answers, that answer is delivered.
    tiebreak: bool = False

    def tiebreak_after(self, idx: int) -> str | None:
        """Partner executor whose answer the local vote can choose against executor idx's,
        or None when no tie-break applies at this step."""
        if not (self.verify and self.tiebreak):
            return None
        e = self.executors[idx]
        return next((p for a, p in self.redundant if a == e), None)

    def verifier_for(self, idx: int) -> str | None:
        if not self.verify or idx >= len(self.executors) - 1:
            return None
        return self.pairing.get(self.executors[idx])

    def next_on_fail(self, idx: int, escalations: int) -> int:
        """One step up per failed check; the last allowed escalation jumps straight to the
        strongest executor, so a failed check is never delivered as the final answer."""
        last = len(self.executors) - 1
        return min(last, idx + 1) if escalations + 1 < self.max_escalations else last

    def step_after_fail(self, idx: int, escalations: int) -> tuple[int, int]:
        """(next executor index, escalations so far) after the check on executor idx failed.
        Like next_on_fail, but steps over an executor whose check is known to fail (D-086);
        a skipped step still counts as an escalation, so the path is unchanged otherwise."""
        failed, last = self.executors[idx], len(self.executors) - 1
        nxt, esc = self.next_on_fail(idx, escalations), escalations + 1
        while nxt < last and [failed, self.executors[nxt]] in self.redundant:
            nxt, esc = self.next_on_fail(nxt, esc), esc + 1
        return nxt, esc

    def route(self, score: float, uncertainty: float = 0.0) -> tuple[int, bool]:
        """Returns (executor index, margin_bumped)."""
        idx = bisect.bisect_right(self.cuts, score)
        if self.margin and idx < len(self.cuts) and self.cuts[idx] - score < uncertainty:
            return idx + 1, True
        return idx, False

    def band(self, idx: int) -> str:
        lo = 0.0 if idx == 0 else self.cuts[idx - 1]
        hi = 10.0 if idx >= len(self.cuts) else self.cuts[idx]
        return f"{lo:.2f}-{hi:.2f}"


@dataclass
class CalibratedPolicy:
    tasks: dict[str, TaskPolicy]
    estimator_version: str
    calibration_hash: str = ""
    meta: dict = field(default_factory=dict)
    length: dict = field(default_factory=dict)  # family -> LengthPolicy fields (N4, P3)

    def length_policy(self, task_type: str):
        from certcascade.calibration.length_fit import LengthPolicy

        d = self.length.get(task_type)
        return LengthPolicy(**d) if d else None

    def for_task(self, task_type: str) -> TaskPolicy | None:
        p = self.tasks.get(task_type)
        if p and p.pooled_into:
            return self.tasks.get(p.pooled_into, p)
        return p

    @property
    def version(self) -> str:
        return "pol-" + sha(json.dumps(self.to_dict(), sort_keys=True), 10)

    def to_dict(self) -> dict:
        return {"tasks": {k: asdict(v) for k, v in self.tasks.items()},
                "estimator_version": self.estimator_version,
                "calibration_hash": self.calibration_hash, "meta": self.meta,
                "length": self.length}

    @classmethod
    def from_dict(cls, d: dict) -> CalibratedPolicy:
        return cls({k: TaskPolicy(**v) for k, v in d["tasks"].items()}, d["estimator_version"],
                   d.get("calibration_hash", ""), d.get("meta", {}), d.get("length", {}))

    def save(self, path) -> None:
        from pathlib import Path

        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path) -> CalibratedPolicy:
        from pathlib import Path

        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
