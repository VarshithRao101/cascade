"""Free-tier autopilot (D-109): finishes every remaining label plan and then runs the whole
evaluation, without waiting for a person. Each label plan is re-run until all its labels exist
(label runs are resumable; quota pauses are waited out). Owner-approved codes are fixed below
(dry-run plans of 2026-10-16). Log: runs/autopilot.log

  pythonw scripts/autopilot.py
"""

from __future__ import annotations

import datetime
import sqlite3
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = str(ROOT / ".venv" / "Scripts" / "cascade.exe")
LOG = ROOT / "runs" / "autopilot.log"
VERIFIERS = ("vis-tests,arith,agree-t1a,agree-t1b,all-a1-b1,all-a1-ar,all-b1-ar,all-a1-vis,"
             "all-b1-vis")

X2 = "runs/x2/config"
X2_PLANS = [  # (splits, approval code, expected labels, extra args)
    ("calibration,validation", "d4e74b3a", 5256, []),
    ("train,audit", "6bf70996", 6764, []),
    ("test", "efdff633", 3012, ["--final-test"]),
]
# D-112: t1a's model was swapped by the provider; main keeps only t1b/t3a test labels (473 each);
# t1a's test answers under the new model come from the swap world (runs/swap41)
MAIN_TEST = ("test", "bdd7052e", 946,
             ["--final-test", "--datasets", "gsm8k,math500,humanevalplus,mbppplus",
              "--executors", "t1b,t3a"])


def log(msg: str) -> None:
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now().isoformat(timespec='seconds')} {msg}\n")


def count(db: str, splits: str, executors: str | None = None) -> int:
    q = f"SELECT count(*) FROM labels WHERE split IN ({','.join('?' * len(splits.split(',')))})"
    args = splits.split(",")
    if executors:
        q += f" AND executor_id IN ({','.join('?' * len(executors.split(',')))})"
        args += executors.split(",")
    try:
        return sqlite3.connect(db, timeout=60).execute(q, args).fetchone()[0]
    except sqlite3.Error:
        return 0


def run(args: list[str], name: str, tries: int = 3) -> int:
    """Runs one step; a failed step is retried (killed by a restart/logoff, D-111)."""
    for i in range(tries):
        rc = _run_once(args, name if i == 0 else f"{name}_retry{i}")
        if rc == 0 or args[1] == "labels":  # label rounds have their own loop
            return rc
        time.sleep(60)
    return rc


def _run_once(args: list[str], name: str) -> int:
    t0 = time.time()
    p = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                       errors="replace",  # D-111: no console window (closing one killed steps)
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = ROOT / "runs" / "autopilot" / f"{name}.log"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(p.stdout + "\n" + p.stderr, encoding="utf-8")
    log(f"{name}: rc={p.returncode} {time.time() - t0:.0f}s")
    return p.returncode


def finish_labels(cfg: str | None, db: str, splits: str, code: str, want: int,
                  extra: list[str], executors: str | None = None) -> None:
    rounds = 0
    while count(db, splits, executors) < want:
        rounds += 1
        before = count(db, splits, executors)
        args = [CLI, "labels", "--splits", splits, "--approve", code, "--workers", "16",
                "--detached", *extra] + (["--config-dir", cfg] if cfg else [])
        rc = run(args, f"labels_{Path(db).parent.name}_{splits.replace(',', '+')}_{rounds}")
        after = count(db, splits, executors)
        log(f"labels {db} {splits}: {after}/{want}")
        if after == before:  # killed (0xC000013A): retry soon; else quota/outage: wait
            time.sleep(60 if rc == 3221225786 else 1800)  # runs are resumable


def checks(cfg: str | None, tag: str, splits: str) -> None:
    """Local lane (GPU voter + offline verifiers; no API): runs as soon as a split is labeled."""
    c = ["--config-dir", cfg] if cfg else []
    name = splits.replace(",", "+")
    run([CLI, "tiebreak-labels", "--splits", splits, *c], f"{tag}_tiebreak_{name}")
    t = ["--final-test"] if "test" in splits.split(",") else []
    run([CLI, "verify-labels", "--splits", splits, "--verifiers", VERIFIERS, "--workers", "4",
         *t, *c], f"{tag}_verify_{name}")


def evaluate(cfg: str | None, tag: str, test: bool) -> None:
    c = ["--config-dir", cfg] if cfg else []
    run([CLI, "calibrate", *c], f"{tag}_calibrate")
    run([CLI, "evaluate-n1", *c], f"{tag}_evaluate_n1")
    run([CLI, "pareto", *c], f"{tag}_pareto")
    run([CLI, "n5-real", "--recall", *c], f"{tag}_n5_real")
    if test:
        run([CLI, "evaluate-n1", "--final-test", *c], f"{tag}_TEST")


def main() -> None:
    import threading

    done = ROOT / "runs" / "autopilot.done"
    if done.exists():  # the scheduled task re-launches it; finished work is not repeated
        return
    log("autopilot started")
    try:  # D-111: no idle sleep/standby while the autopilot runs (released when it exits;
        import ctypes  # changes no power settings). Standby cut the network on 2026-10-19.

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)
    except (AttributeError, OSError):
        pass
    db_x2 = str(ROOT / "runs" / "x2" / "cascade.db")
    db_main = str(ROOT / "runs" / "cascade.db")
    splits, code, want, extra = MAIN_TEST

    def main_test() -> None:  # MotAPI lane: runs in parallel with the xKiro lane
        finish_labels(None, db_main, splits, code, want, extra, executors="t1b,t3a")
        checks(None, "main", "test")
        run([CLI, "evaluate-n1", "--final-test"], "main_TEST")

    import queue

    local: queue.Queue = queue.Queue()

    def local_lane() -> None:  # GPU/CPU lane: checks each finished x2 plan while labels go on
        while (sp := local.get()) is not None:
            checks(X2, "x2", sp)

    lanes = [threading.Thread(target=main_test), threading.Thread(target=local_lane)]
    for t in lanes:
        t.start()
    for sp, cd, wn, ex in X2_PLANS:  # xKiro lane
        finish_labels(X2, db_x2, sp, cd, wn, ex)
        local.put(sp)
    local.put(None)
    lanes[1].join()
    evaluate(X2, "x2", test=True)
    lanes[0].join()
    done.write_text(datetime.datetime.now().isoformat(), encoding="utf-8")
    log("autopilot finished")


if __name__ == "__main__":
    main()
