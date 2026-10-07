"""D-098 regression check: re-run every stored CODE answer's hidden tests with the sandbox
guard on, and compare with the stored grade. Free (no model calls); read-only on the DB.

Usage: python scripts/regrade_code_guard.py [--workers 6] [--limit 0]
"""

from __future__ import annotations

import argparse
import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from certcascade.evalkit.datasets import load_split
from certcascade.evalkit.grading import grade_code


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--db", default="runs/cascade.db")
    a = ap.parse_args()
    items = {}
    for ds in ("humanevalplus", "mbppplus"):
        for sp in ("train", "audit", "calibration", "validation"):
            items.update({it.id: it for it in load_split(ds, sp)})
    rows = sqlite3.connect(a.db).execute(
        "SELECT item_id, executor_id, text, correct FROM labels "
        "WHERE dataset IN ('humanevalplus','mbppplus') AND executor_id LIKE 't%'").fetchall()
    rows = [r for r in rows if r[0] in items and r[2]]
    if a.limit:
        rows = rows[:a.limit]

    def one(r):
        ok, _ = grade_code(r[2], items[r[0]])
        return r[0], r[1], int(r[3]), int(ok)

    with ThreadPoolExecutor(a.workers) as pool:
        out = list(pool.map(one, rows))
    flips = [(i, e, old, new) for i, e, old, new in out if old != new]
    print(f"{len(out)} code answers re-graded with the guard; {len(flips)} grade changes")
    print("by direction:", Counter((old, new) for _, _, old, new in flips))
    for f in flips[:20]:
        print("  ", f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
