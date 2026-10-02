"""Itemized cost ledger: every row goes to SQLite AND an append-only JSONL file (docs/12 §3)."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from certcascade.core.errors import LedgerMismatchError
from certcascade.core.ids import now_iso
from certcascade.core.types import CostRow
from certcascade.storage.db import Database

_COLS = (
    "ts", "run_id", "query_id", "session_id", "turn", "stage", "component", "executor_id",
    "model_name", "model_fingerprint", "cost_term", "tokens_in", "tokens_out", "cached_tokens",
    "cost_usd", "latency_ms", "energy_j", "energy_kind", "price_version", "prompt_hash",
    "cell_id", "extra",
)


class Ledger:
    def __init__(self, db: Database, runs_dir: str | Path) -> None:
        self.db = db
        self.runs_dir = Path(runs_dir)
        self._lock = threading.Lock()

    def jsonl_path(self, run_id: str) -> Path:
        return self.runs_dir / run_id / "ledger.jsonl"

    def write(self, rows: list[CostRow]) -> None:
        if not rows:
            return
        ts = now_iso()
        records = []
        for r in rows:
            d = r.model_dump()
            d["ts"] = ts
            records.append(d)
        sql = f"INSERT INTO ledger_events ({','.join(_COLS)}) VALUES ({','.join('?' * len(_COLS))})"
        self.db.executemany(sql, [
            tuple(json.dumps(d[c]) if c == "extra" else d[c] for c in _COLS) for d in records
        ])
        with self._lock:
            by_run: dict[str, list[dict]] = {}
            for d in records:
                by_run.setdefault(d["run_id"], []).append(d)
            for run_id, ds in by_run.items():
                p = self.jsonl_path(run_id)
                p.parent.mkdir(parents=True, exist_ok=True)
                with p.open("a", encoding="utf-8") as f:
                    for d in ds:
                        f.write(json.dumps(d, sort_keys=True) + "\n")

    def totals_sqlite(self, run_id: str) -> tuple[int, float, int, int]:
        r = self.db.query(
            "SELECT COUNT(*), COALESCE(SUM(cost_usd),0), COALESCE(SUM(tokens_in),0), "
            "COALESCE(SUM(tokens_out),0) FROM ledger_events WHERE run_id=?", (run_id,))[0]
        return int(r[0]), float(r[1]), int(r[2]), int(r[3])

    def totals_jsonl(self, run_id: str) -> tuple[int, float, int, int]:
        p = self.jsonl_path(run_id)
        n, cost, tin, tout = 0, 0.0, 0, 0
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                d = json.loads(line)
                n += 1
                cost += d["cost_usd"]
                tin += d["tokens_in"]
                tout += d["tokens_out"]
        return n, cost, tin, tout

    def reconcile(self, run_id: str) -> tuple[int, float]:
        """Raise LedgerMismatchError unless SQLite and JSONL agree. Returns (rows, cost)."""
        a, b = self.totals_sqlite(run_id), self.totals_jsonl(run_id)
        if a[0] != b[0] or a[2:] != b[2:] or abs(a[1] - b[1]) > 1e-9:
            raise LedgerMismatchError(f"run {run_id}: sqlite={a} jsonl={b}")
        return a[0], a[1]
