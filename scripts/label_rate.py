"""Print '<labels in the last 10 minutes> <total labels>' for the label watchdog.

Optional argument: comma-separated executor ids; then the recent count covers only those
executors (one watchdog lane per executor group, D-091). The total is always all labels.
"""

import sqlite3
import sys

c = sqlite3.connect("runs/cascade.db", timeout=30)
q = ("SELECT count(*) FROM labels WHERE ts > "
     "strftime('%Y-%m-%dT%H:%M:%S', 'now', '-10 minutes')")
ex = [e for e in (sys.argv[1].split(",") if len(sys.argv) > 1 else []) if e]
if ex:
    q += f" AND executor_id IN ({','.join('?' * len(ex))})"
recent = c.execute(q, ex).fetchone()[0]
total = c.execute("SELECT count(*) FROM labels WHERE executor_id LIKE 't%'").fetchone()[0]
print(recent, total)
