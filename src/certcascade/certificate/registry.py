"""Cell certificate registry (N5; docs/03 N5, docs/08 §7).

Persistence of cell states, lookup with an UNCERTIFIED default, dependency-based revocation
(localized, like-with-like fingerprints) with history and change-event records, the dynamic
fail-safe map F(c), and reissue after recertification (new epoch).
"""

from __future__ import annotations

import json

from certcascade.certificate import answer_cert
from certcascade.core.ids import now_iso
from certcascade.core.types import CellKey, CellState
from certcascade.storage.db import Database

ANSWER_CERTS = True  # D-106 ablation flag: answer certificates follow cell revocation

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

    def revoke(self, component: str, new_fingerprint: str, reason: str,
               kind: str = "model") -> list[str]:
        """Revoke every non-revoked cell whose deps include `component` with a different
        fingerprint of the same method ("meta:" vs "probe:"). Records one change event.
        Returns the revoked cell ids."""
        revoked: list[str] = []
        epochs: list[tuple[str, int]] = []
        old_fp = None
        new_method = new_fingerprint.split(":")[0] if ":" in new_fingerprint else None
        for s in self.list_cells():
            fp = s.deps.get(component)
            if fp is None or fp == new_fingerprint or s.state == "REVOKED":
                continue
            if new_method and ":" in fp and fp.split(":")[0] != new_method:
                continue  # different fingerprint method: not comparable
            old_fp = fp
            self.db.execute(
                "UPDATE cert_cells SET state='REVOKED', revoked_at=?, revoke_reason=? "
                "WHERE cell_id=?", (now_iso(), reason, s.key.cell_id))
            self._history(s.key.cell_id, s.epoch, s.state, "REVOKED", reason)
            revoked.append(s.key.cell_id)
            epochs.append((s.key.cell_id, s.epoch))
        recalled: list[str] = []
        if epochs and ANSWER_CERTS:  # D-106: answers issued in the uncertified window
            since = answer_cert.window_start(self.db, component, old_fp)
            recalled = answer_cert.revoke_cells(self.db, epochs, since, reason)
        self.db.execute(
            "INSERT INTO change_events (ts, kind, component, old_fp, new_fp, detail, "
            "cells_revoked) VALUES (?,?,?,?,?,?,?)",
            (now_iso(), kind, component, old_fp, new_fingerprint,
             json.dumps({"reason": reason, "answers_revoked": len(recalled)}), len(revoked)))
        return revoked

    def adopt_dep(self, base: str, key: str, value: str) -> int:
        """Add dependency `key`=`value` to every live cell that depends on `base` but has no
        `key` yet (e.g. a behavioral baseline taken after calibration). Returns the count."""
        n = 0
        for s in self.list_cells():
            if s.state == "REVOKED" or base not in s.deps or key in s.deps:
                continue
            deps = dict(s.deps)
            deps[key] = value
            self.db.execute("UPDATE cert_cells SET deps=? WHERE cell_id=?",
                            (json.dumps(deps, sort_keys=True), s.key.cell_id))
            n += 1
        return n

    def adopt_placeholder(self, key: str, placeholder: str, value: str) -> int:
        """Replace a placeholder dependency (recorded when the component's fingerprint was not
        available at calibration, e.g. tiebreak="local") with its first observed value.
        Adoption is not a change (D-113). Returns the count."""
        n = 0
        for s in self.list_cells():
            if s.state == "REVOKED" or s.deps.get(key) != placeholder:
                continue
            deps = dict(s.deps)
            deps[key] = value
            self.db.execute("UPDATE cert_cells SET deps=? WHERE cell_id=?",
                            (json.dumps(deps, sort_keys=True), s.key.cell_id))
            n += 1
        return n

    def revoke_cell(self, cell_id: str, reason: str, kind: str = "eprocess") -> bool:
        """Revoke one cell (e.g. an e-process alarm on its audited error)."""
        rows = self.db.query("SELECT * FROM cert_cells WHERE cell_id=?", (cell_id,))
        if not rows or rows[0]["state"] == "REVOKED":
            return False
        s = self._from_row(rows[0])
        self.db.execute("UPDATE cert_cells SET state='REVOKED', revoked_at=?, revoke_reason=? "
                        "WHERE cell_id=?", (now_iso(), reason, cell_id))
        self._history(cell_id, s.epoch, s.state, "REVOKED", reason)
        if ANSWER_CERTS:  # no component: the whole current epoch is the uncertified window
            answer_cert.revoke_cells(self.db, [(cell_id, s.epoch)], None, reason)
        self.db.execute(
            "INSERT INTO change_events (ts, kind, component, old_fp, new_fp, detail, "
            "cells_revoked) VALUES (?,?,?,?,?,?,?)",
            (now_iso(), kind, cell_id, None, None, json.dumps({"reason": reason}), 1))
        return True

    def retire_except(self, keep: set[str], reason: str) -> int:
        """Revoke every live cell not in `keep` (cells of a superseded calibration)."""
        n = 0
        for c in self.list_cells():
            if c.key.cell_id not in keep and c.state != "REVOKED":
                self.db.execute("UPDATE cert_cells SET state='REVOKED', revoked_at=?, "
                                "revoke_reason=? WHERE cell_id=?",
                                (now_iso(), reason, c.key.cell_id))
                self._history(c.key.cell_id, c.epoch, c.state, "REVOKED", reason)
                n += 1
        return n

    def failsafe_for(self, key: CellKey, order: list[str]) -> CellState | None:
        """F(c): the cheapest CERTIFIED cell of the same task whose executor is stronger
        (later in `order`). None if no such cell exists (deliver low assurance)."""
        if key.executor_id not in order:
            return None
        rank = order.index(key.executor_id)
        best: CellState | None = None
        for s in self.list_cells("CERTIFIED"):
            if s.key.task_type != key.task_type or s.key.executor_id not in order:
                continue
            r = order.index(s.key.executor_id)
            if r > rank and (best is None or r < order.index(best.key.executor_id)):
                best = s
        return best

    def reissue(self, s: CellState, reason: str) -> None:
        """Store a recertified cell (new epoch, new deps) as CERTIFIED or keep it revoked."""
        self.upsert(s)
        self._history(s.key.cell_id, s.epoch, "REVOKED", s.state, reason)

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
