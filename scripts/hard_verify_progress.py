"""Progress report for the hard_B verifier run (D-124): verifier labels per verifier, pass rate on
right and wrong answers (a verifier must pass right answers and reject wrong ones).

Reads only the world database; no model calls.
Usage: python scripts/hard_verify_progress.py --db runs/hard_B/cascade.db [--out FILE]
"""

from __future__ import annotations

import argparse
import datetime as dt
import sqlite3
from pathlib import Path

ANSWERS = 7785  # approved label plan 36ffe16f: every answer gets the judge (plan 61eba569)


def report(db: str) -> str:
    con = sqlite3.connect(db)
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    rows = con.execute(
        "SELECT v.verifier_id, COUNT(*), SUM(v.applicable), "
        "AVG(CASE WHEN v.applicable = 1 AND l.correct = 1 THEN v.passed END), "
        "AVG(CASE WHEN v.applicable = 1 AND l.correct = 0 THEN v.passed END), SUM(v.cost_usd) "
        "FROM verifier_labels v JOIN labels l ON l.item_id = v.item_id "
        "AND l.executor_id = v.executor_id AND l.prompt_hash = v.prompt_hash AND l.sample = 0 "
        "GROUP BY 1 ORDER BY 1").fetchall()
    con.close()
    now = dt.datetime.now(dt.UTC)
    judge = next((r[1] for r in rows if r[0].startswith("judge")), 0)
    out = [f"# hard_B verifier labels — {now:%Y-%m-%d %H:%M} UTC", "",
           f"**judge: {judge:,} / {ANSWERS:,} answers ({judge / ANSWERS:.1%})**", "",
           "| verifier | rows | applicable | pass on right answers | pass on wrong answers "
           "| list cost $ |", "|---|---|---|---|---|---|"]
    pct = lambda x: "-" if x is None else f"{x:.0%}"  # noqa: E731
    for vid, n, app, right, wrong, cost in rows:
        out.append(f"| {vid} | {n} | {app or 0} | {pct(right)} | {pct(wrong)} | {cost or 0:.2f} |")
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="runs/hard_B/cascade.db")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    text = report(a.db)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
