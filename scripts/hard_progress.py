"""Progress report for the HARD-suite label run (D-122): labels done, accuracy, truncation, ETA.

Reads only the world database and the frozen splits; makes no model calls.
Usage:
  python scripts/hard_progress.py --db runs/hard_B/cascade.db [--started ISO] [--out PROGRESS.md]
Prints the markdown report; the last line is STATE=done or STATE=labels.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sqlite3
from collections import defaultdict
from pathlib import Path

DATASETS = ("omnimath", "olympiadbench", "supergpqa", "codecontests")
SPLITS = ("train", "audit", "calibration", "validation")
EXECUTORS = ("t1a", "t1b", "t3a")


def target_ids() -> set[str]:
    from certcascade.evalkit.datasets import load_split

    return {it.id for d in DATASETS for s in SPLITS for it in load_split(d, s)}


def report(db: str, started: str | None) -> tuple[str, bool]:
    ids = target_ids()
    total = len(ids) * len(EXECUTORS)
    con = sqlite3.connect(db)
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # fold the WAL in before the db is copied
    rows = con.execute("SELECT item_id, dataset, executor_id, correct, finish_reason, ts "
                       "FROM labels WHERE sample = 0").fetchall()
    con.close()
    rows = [r for r in rows if r[0] in ids and r[2] in EXECUTORS]
    done = len({(r[0], r[2]) for r in rows})
    acc: dict[tuple[str, str], list[int]] = defaultdict(list)
    trunc: dict[str, int] = defaultdict(int)
    for _, ds, ex, ok, fin, _ in rows:
        acc[(ex, ds)].append(int(ok or 0))
        trunc[ex] += fin == "length"
    now = dt.datetime.now(dt.UTC)
    lines = [f"# HARD-suite labels (world hard_B) — {now:%Y-%m-%d %H:%M} UTC", "",
             f"**{done:,} / {total:,} labels ({done / total:.1%})**", ""]
    if started:
        t0 = dt.datetime.fromisoformat(started)
        new = sum(1 for r in rows if r[5] and dt.datetime.fromisoformat(r[5]) >= t0)
        mins = max((now - t0).total_seconds() / 60, 1)
        rate = new / mins
        eta = f"{(total - done) / rate / 60:.1f} h" if rate > 0 else "unknown"
        lines += [f"This run: {new} new labels in {mins:.0f} min ({rate:.1f}/min); "
                  f"ETA at this rate: {eta}", ""]
    lines += ["| executor | labels | " + " | ".join(DATASETS) + " | cut off (length) |",
              "|---|---|" + "---|" * len(DATASETS) + "---|"]
    for ex in EXECUTORS:
        n = sum(len(acc[(ex, d)]) for d in DATASETS)
        cells = [f"{sum(v) / len(v):.0%} (n={len(v)})" if (v := acc[(ex, d)]) else "-"
                 for d in DATASETS]
        lines.append(f"| {ex} | {n} | " + " | ".join(cells) + f" | {trunc[ex]} |")
    return "\n".join(lines) + "\n", done >= total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="runs/hard_B/cascade.db")
    ap.add_argument("--started", default=None, help="ISO time this run started (for the ETA)")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    text, finished = report(a.db, a.started)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    print("STATE=done" if finished else "STATE=labels")


if __name__ == "__main__":
    main()
