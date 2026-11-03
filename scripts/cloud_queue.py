"""Runner for the cloud job queue (D-125; jobs in cloud/queue.json).

Picks the first unfinished job, restores its database from the data-queue checkout (_queue),
re-checks the owner's approval code, runs the job for at most --minutes (saving the database and
PROGRESS.md every 30 min), and when the job is complete runs its free follow-up commands.
Prints one final line: STATE=<run|done|plan_changed|empty> NAME=<job>.
Usage: python scripts/cloud_queue.py --minutes 300 [--queue-dir _queue]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import threading
from pathlib import Path

SAVE_EVERY_S = 1800
SUMMARY_RE = re.compile(r"^run \S+: done=(\d+) skipped=\d+ errors=(\d+)", re.M)
# Quota, rate-limit and outage errors pass; a run that hit them is never complete (D-127).
TEMPORARY_RE = re.compile(r"resting \d+ min|quota|RateLimitError|\b429\b|retired for today|"
                          r"too many requests|CIRCUIT OPEN", re.I)
# Follow-up commands (calibrate) need the difficulty estimator; CPU torch keeps it small.
POST_DEPS = ["python -m pip install -q torch --index-url https://download.pytorch.org/whl/cpu",
             "python -m pip install -q -e .[estimator]"]


def is_complete(rc: int, out: str) -> tuple[bool, int | None, int | None]:
    """(complete, done, errors) of a job run. Complete = the command ran to its end without a
    STOPPED line, and nothing failed, or a rerun made no progress on persistent errors (those
    are reported, not retried forever). D-127: an all-quota rerun (done=0) is NOT complete;
    before, it marked N4 done at 60%."""
    m = list(SUMMARY_RE.finditer(out))
    done_n, errs = (int(m[-1].group(1)), int(m[-1].group(2))) if m else (None, None)
    if rc != 0 or not m or "STOPPED" in out:
        return False, done_n, errs
    return errs == 0 or (done_n == 0 and not TEMPORARY_RE.search(out)), done_n, errs


def sh(cmd: str, log: Path | None = None, timeout_s: float | None = None) -> tuple[int, str]:
    """Run a CLI command (no shell); output also goes to `log`. rc 124 = stopped at the limit."""
    p = subprocess.Popen(shlex.split(cmd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    try:
        out, _ = p.communicate(timeout=timeout_s)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        p.terminate()
        try:
            out, _ = p.communicate(timeout=90)
        except subprocess.TimeoutExpired:
            p.kill()
            out, _ = p.communicate()
        rc = 124
    out = "\n".join(line for line in out.splitlines() if "LiteLLM" not in line)
    if log:
        log.write_text(out, encoding="utf-8")
    return rc, out


def git(qdir: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=qdir, check=False, capture_output=True)


def progress(job: dict, db: str) -> str:
    pr = job["progress"]
    con = sqlite3.connect(db)
    rows = con.execute(f"SELECT {pr['group']}, COUNT(*), AVG(correct) FROM {pr['table']} "
                       f"GROUP BY {pr['group']} ORDER BY {pr['group']}").fetchall()
    con.close()
    done = sum(r[-2] for r in rows)
    cols = pr["group"].replace(" ", "").split(",")
    lines = [f"# {job['name']}: {job['what']}",
             f"{dt.datetime.now(dt.UTC):%Y-%m-%d %H:%M} UTC", "",
             f"**{done:,} / {pr['total']:,} ({done / pr['total']:.1%})**", "",
             "| " + " | ".join(cols) + " | n | accuracy |", "|" + "---|" * (len(cols) + 2)]
    lines += ["| " + " | ".join(str(c) for c in r[:-2]) + f" | {r[-2]} | {r[-1] or 0:.0%} |"
              for r in rows]
    return "\n".join(lines) + "\n"


def save(job: dict, jdir: Path, qdir: Path, state: str, note: str) -> None:
    src = sqlite3.connect(job["db"])
    dst = sqlite3.connect(jdir / "cascade.db")
    src.backup(dst)  # consistent copy even while the job writes
    dst.close()
    src.close()
    (jdir / "PROGRESS.md").write_text(progress(job, job["db"]), encoding="utf-8")
    (jdir / "STATE").write_text(state + "\n", encoding="utf-8")
    git(qdir, "add", "-A")
    git(qdir, "-c", "user.name=cascade-cloud",
        "-c", "user.email=cascade-cloud@users.noreply.github.com",
        "commit", "-q", "-m", f"{job['name']}: {note}")
    for _ in range(3):
        if subprocess.run(["git", "push", "-q", "origin", "HEAD:data-queue"], cwd=qdir,
                          capture_output=True).returncode == 0:
            break


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, required=True)
    ap.add_argument("--queue-dir", default="_queue")
    ap.add_argument("--queue-file", default="cloud/queue.json")
    a = ap.parse_args()
    qdir = Path(a.queue_dir)
    jobs = json.loads(Path(a.queue_file).read_text("utf-8"))["jobs"]
    job = next((j for j in jobs if (qdir / j["name"] / "STATE").exists() is False
                or (qdir / j["name"] / "STATE").read_text().strip() == "run"), None)
    if job is None:
        print("STATE=empty NAME=-")
        return 0
    jdir = qdir / job["name"]
    jdir.mkdir(parents=True, exist_ok=True)
    Path(job["db"]).parent.mkdir(parents=True, exist_ok=True)
    if (jdir / "cascade.db").exists():
        shutil.copy(jdir / "cascade.db", job["db"])
    logs = jdir / "logs"
    logs.mkdir(exist_ok=True)

    _, plan = sh(job["plan"], logs / "plan.txt")
    if f"Approval code for this exact plan: {job['approval']}" not in plan:
        save(job, jdir, qdir, "plan_changed", "plan differs from the approved one; stopped")
        print(plan[-1500:])
        print(f"STATE=plan_changed NAME={job['name']}")
        return 1

    stop = threading.Event()

    def saver() -> None:
        while not stop.wait(SAVE_EVERY_S):
            try:
                save(job, jdir, qdir, "run", "live progress")
            except Exception as e:  # noqa: BLE001 - a failed live save must not stop the job
                print(f"[live save] {e}", file=sys.stderr)

    t = threading.Thread(target=saver, daemon=True)
    t.start()
    rc, out = sh(job["cmd"], logs / "run_last.txt", timeout_s=a.minutes * 60)
    stop.set()
    t.join(timeout=5)
    print("\n".join(out.splitlines()[-25:]))
    complete, done_n, errs = is_complete(rc, out)
    state = "done" if complete else "run"
    if complete:
        reports = jdir / "reports"
        reports.mkdir(exist_ok=True)
        if job.get("post"):
            for i, cmd in enumerate(POST_DEPS, 1):
                prc, _ = sh(cmd, reports / f"post_deps_{i}.log")
                print(f"post deps: rc={prc}  {cmd}")
        for i, cmd in enumerate(job.get("post", []), 1):
            prc, _ = sh(cmd, reports / f"post_{i:02d}.log")
            print(f"post {i}: rc={prc}  {cmd}")
        runs_dir = Path(job["db"]).parent
        for md in runs_dir.glob("*.md"):
            shutil.copy(md, reports / md.name)
    save(job, jdir, qdir, state, f"rc={rc} done={done_n} errors={errs}")
    print(f"STATE={state} NAME={job['name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
