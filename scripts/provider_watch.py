"""Live provider monitor (step 3 toward a real, logged model change): every --hours, run
`cascade check-changes --probe` (16 behavioural canaries per executor) on each world, log
the result, and keep going. A detected change revokes cells, which revokes and recalls the
answer certificates issued since the last good check (D-106). Free on our keys; list price
about $0.02 per run per world. Log: runs/provider_watch.log

  pythonw scripts/provider_watch.py --hours 6
"""

from __future__ import annotations

import argparse
import datetime
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / ".venv" / "Scripts" / "cascade.exe"
WORLDS = {"motapi": (None, "0892af31"), "x2": ("runs/x2/config", "34f053c2")}
LOG = ROOT / "runs" / "provider_watch.log"


def log(msg: str) -> None:
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now().isoformat(timespec='seconds')} {msg}\n")


def run_once() -> None:
    for name, (cfg, code) in WORLDS.items():
        args = [str(CLI), "check-changes", "--probe", "--approve", code]
        if cfg:
            args += ["--config-dir", cfg]
        try:
            # no console window (D-111): a closed console killed probes with 0xC000013A (D-127)
            p = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=3600,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            lines = [ln for ln in (p.stdout + p.stderr).splitlines()
                     if ln.strip() and "LiteLLM" not in ln and "Loading weights" not in ln
                     and "cost map" not in ln]
            log(f"[{name}] rc={p.returncode} " + " | ".join(lines[-6:])[:900])
        except subprocess.TimeoutExpired:
            log(f"[{name}] timeout")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=6.0)
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    log(f"provider watch started (every {a.hours} h)")
    while True:
        run_once()
        if a.once:
            return 0
        time.sleep(a.hours * 3600)


if __name__ == "__main__":
    sys.exit(main())
