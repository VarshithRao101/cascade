#!/usr/bin/env bash
# Save the hard_B verifier run (D-124) to the data-hard-b branch checked out in _data:
# database (SQLite backup copy, safe while the job writes), VERIFY_PROGRESS.md, optional reports.
# Usage: bash scripts/hard_verify_save.sh [commit message]
set -u
msg="${1:-hard_B verifiers}"
python scripts/hard_verify_progress.py --db runs/hard_B/cascade.db --out _data/VERIFY_PROGRESS.md \
  > /dev/null || { echo "verifier progress report failed" >&2; exit 1; }
python -c "import sqlite3; s=sqlite3.connect('runs/hard_B/cascade.db'); d=sqlite3.connect('_data/cascade.db'); s.backup(d); d.close(); s.close()"
(
  cd _data
  git config user.name "cascade-cloud"
  git config user.email "cascade-cloud@users.noreply.github.com"
  git add -A
  git commit -q -m "$msg: $(sed -n 3p VERIFY_PROGRESS.md | tr -d '*')" || true
  for i in 1 2 3; do git push -q origin HEAD:data-hard-b && break; sleep 10; done
)
