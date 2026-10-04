"""Print '<labels in the last 10 minutes> <total labels>' for the label watchdog."""

import sqlite3

c = sqlite3.connect("runs/cascade.db", timeout=30)
recent = c.execute("SELECT count(*) FROM labels WHERE ts > "
                   "strftime('%Y-%m-%dT%H:%M:%S', 'now', '-10 minutes')").fetchone()[0]
total = c.execute("SELECT count(*) FROM labels WHERE executor_id LIKE 't%'").fetchone()[0]
print(recent, total)
