"""Monthly GitHub Actions minutes budget for the long cloud jobs (D-125): keeps everything inside
the free plan (2,000 Linux minutes per month on a private repo).

State: BUDGET.json on the private branch `data-budget` ({"2026-11": minutes_used, ...}); every
long job adds its own minutes at the end. Short jobs (tests, the daily commits workflow) are not
counted; they live in RESERVE. No API calls: GITHUB_TOKEN cannot read billing.
Usage:
  python scripts/actions_budget.py remaining --file _budget/BUDGET.json   # prints minutes left
  python scripts/actions_budget.py add 37 --file _budget/BUDGET.json      # record 37 minutes
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

FREE_MINUTES = 2000   # GitHub Free, private repos, Linux (Windows counts double)
RESERVE = 400         # weekly + push-triggered tests, monthly Windows test, daily commits, gates
CAP = FREE_MINUTES - RESERVE


def month() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m")


def load(path: Path) -> dict[str, float]:
    return json.loads(path.read_text("utf-8")) if path.exists() else {}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["remaining", "add"])
    ap.add_argument("minutes", nargs="?", type=float, default=0.0)
    ap.add_argument("--file", default="_budget/BUDGET.json")
    a = ap.parse_args()
    path = Path(a.file)
    data = load(path)
    m = month()
    if a.cmd == "add":
        data[m] = round(data.get(m, 0.0) + a.minutes, 1)
        path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"{m}: {data[m]:.0f} of {CAP} minutes used")
    else:
        print(int(max(CAP - data.get(m, 0.0), 0)))


if __name__ == "__main__":
    main()
