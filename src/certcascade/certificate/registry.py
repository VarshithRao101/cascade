"""Cell certificate registry (skeleton). Lifecycle logic (fingerprint probes, fail-safe,
replay, carry-over, audits, e-process) arrives in P6; see docs/03 N5 and docs/08 §7.

What exists now: persistence of cell states, lookup with an UNCERTIFIED default,
dependency-based revocation with history and change-event records.
"""

from __future__ import annotations

import json

from certcascade.core.ids import now_iso
from certcascade.core.types import CellKey, CellState
from certcascade.storage.db import Database


class SqliteCellRegistry:
    def __init__(self, db: Database, default_epsilon: float, default_delta: float) -> None:
        self.db = db
        self.default_epsilon = default_epsilon
        self.default_delta = default_delta

    # ----- read -----
    def lookup(self, key: CellKey) -> CellState:
        rows = self.db.query("SELECT * FROM cert_cells WHERE cell_id=?", (key.cell_id,))
        if not rows:
            return CellState(key=key, epsilon=self.default_epsilon, delta=self.default_delta)
        return self._from_row(rows[0])

    def list_cells(self, state: str | None = None) -> list[CellState]:
        if state:
            rows = self.db.query(
                "SELECT * FROM cert_cells WHERE state=? ORDER BY cell_id", (state,))
        else:
            rows = self.db.query("SELECT * FROM cert_cells ORDER BY cell_id")
        return [self._from_row(r) for r in rows]

    # ----- write -----
    def upsert(self, s: CellState) -> None:
        old = self.db.query("SELECT state FROM cert_cells WHERE cell_id=?", (s.key.cell_id,))
        k = s.key
        self.db.execute(
            """INSERT INTO cert_cells (cell_id, task_type, executor_id, verifier_id, band,
                 length_class, session_state, state, epsilon, delta, n, k, p_value, threshold,
                 epoch, deps, failsafe_target, issued_at, revoke_reason)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(cell_id) DO UPDATE SET state=excluded.state, epsilon=excluded.epsilon,
                 delta=excluded.delta, n=excluded.n, k=excluded.k, p_value=excluded.p_value,
                 threshold=excluded.threshold, epoch=excluded.epoch, deps=excluded.deps,
                 failsafe_target=excluded.failsafe_target, issued_at=excluded.issued_at,
                 revoke_reason=excluded.revoke_reason""",
            (k.cell_id, k.task_type, k.executor_id, k.verifier_id, k.band, k.length_class,
             k.session_state, s.state, s.epsilon, s.delta, s.n, s.k, s.p_value, s.threshold,
             s.epoch, json.dumps(s.deps, sort_keys=True), s.failsafe_target, now_iso(),
             s.revoke_reason),
        )
        old_state = old[0]["state"] if old else None
        if old_state != s.state:
            self._history(k.cell_id, s.epoch, old_state, s.state, s.revoke_reason or "upsert")

    def revoke(self, component: str, new_fingerprint: str, reason: str) -> list[str]:
        """Revoke every non-revoked cell whose deps include `component` with a different
        fingerprint. Records one change event. Returns the revoked cell ids."""
        revoked: list[str] = []
        old_fp = None
        for s in self.list_cells():
            fp = s.deps.get(component)
            if fp is None or fp == new_fingerprint or s.state == "REVOKED":
                continue
            old_fp = fp
            self.db.execute(
                "UPDATE cert_cells SET state='REVOKED', revoked_at=?, revoke_reason=? "
                "WHERE cell_id=?", (now_iso(), reason, s.key.cell_id))
            self._history(s.key.cell_id, s.epoch, s.state, "REVOKED", reason)
            revoked.append(s.key.cell_id)
        self.db.execute(
            "INSERT INTO change_events (ts, kind, component, old_fp, new_fp, detail, "
            "cells_revoked) VALUES (?,?,?,?,?,?,?)",
            (now_iso(), "model", component, old_fp, new_fingerprint,
             json.dumps({"reason": reason}), len(revoked)))
        return revoked

    # ----- helpers -----
    def _history(self, cell_id: str, epoch: int, old: str | None, new: str, reason: str) -> None:
        self.db.execute(
            "INSERT INTO cert_history (ts, cell_id, epoch, old_state, new_state, reason) "
            "VALUES (?,?,?,?,?,?)", (now_iso(), cell_id, epoch, old, new, reason))

    @staticmethod
    def _from_row(r) -> CellState:
        key = CellKey(task_type=r["task_type"], executor_id=r["executor_id"],
                      verifier_id=r["verifier_id"], band=r["band"],
                      length_class=r["length_class"], session_state=r["session_state"])
        return CellState(
            key=key, state=r["state"], epsilon=r["epsilon"], delta=r["delta"], n=r["n"] or 0,
            k=r["k"] or 0, p_value=r["p_value"], threshold=r["threshold"], epoch=r["epoch"] or 0,
            deps=json.loads(r["deps"] or "{}"), failsafe_target=r["failsafe_target"],
            revoke_reason=r["revoke_reason"],
        )
