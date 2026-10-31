#!/usr/bin/env bash
# Save hard_B label progress to the data-hard-b branch checked out in _data (D-122).
# Safe while the label job is still writing: the db is copied with SQLite's backup API.
# Usage: bash scripts/hard_save.sh "$STARTED"   (prints STATE=labels|done last)
set -u
started="${1:-}"
if ! python scripts/hard_progress.py --db runs/hard_B/cascade.db ${started:+--started "$started"} \
     --out _data/PROGRESS.md > report.txt; then
  echo "progress report failed; STATE left unchanged" >&2
  exit 1
fi
state=$(tail -1 report.txt | sed -n 's/^STATE=//p')
case "$state" in labels|done) echo "$state" > _data/STATE ;; *) echo "bad state '$state'" >&2; exit 1 ;; esac
python -c "import sqlite3; s=sqlite3.connect('runs/hard_B/cascade.db'); d=sqlite3.connect('_data/cascade.db'); s.backup(d); d.close(); s.close()"
(
  cd _data
  git config user.name "cascade-cloud"
  git config user.email "cascade-cloud@users.noreply.github.com"
  git add -A
  git commit -q -m "hard_B labels: $(sed -n 3p PROGRESS.md | tr -d '*')" || true
  for i in 1 2 3; do git push -q origin HEAD:data-hard-b && break; sleep 10; done
)
cat report.txt
