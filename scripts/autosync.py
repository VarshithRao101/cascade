"""Auto-commit and push every file change to the private GitHub repo.

Runs in the background with no dependencies beyond git and the standard library.
Safety checks before every push:
  1. The GitHub repo must be PRIVATE (an anonymous API call returns 404). If it is
     public, nothing is pushed: public disclosure can destroy patent novelty (docs/17).
  2. No staged path may look like a secret (.env, keys, certificates).
  3. No added line may look like a credential value (any file, including .env.example).
Usage:
  python scripts/autosync.py            # loop forever (default every 15 s)
  python scripts/autosync.py --once     # single sync, then exit
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LOG = REPO_ROOT / ".autosync.log"
OWNER_REPO = "VarshithRao101/cascade"
SECRET_PATTERNS = [
    r"(^|/)\.env($|\.)(?!example$)",
    r"\.(key|pem|pfx|p12)$",
    r"(^|/)secrets?/",
    r"id_(rsa|ed25519)",
]

# A NAME containing key/token/secret/password, assigned a 16+ character value that mixes
# letters and digits. An ALL-CAPS env-var NAME as the value (`api_key_env:
# CASCADE_AGGREGATOR_KEY_2`) is a name, not a secret, and is skipped. Plus the common "sk-"
# key prefix anywhere.
SECRET_CONTENT = re.compile(
    r"(?i)\b[A-Z0-9_]*(?:key|token|secret|passw(?:or)?d)[A-Z0-9_]*\s*[=:]\s*['\"]?"
    r"(?-i:(?![A-Z][A-Z0-9]*_[A-Z0-9_]*(?![A-Za-z0-9\-./+])))"
    r"(?=[A-Za-z0-9_\-./+]*\d)(?=[A-Za-z0-9_\-./+]*[A-Za-z])[A-Za-z0-9_\-./+]{16,}"
    r"|\bsk-[A-Za-z0-9_\-]{20,}"
)


def log(msg: str) -> None:
    line = f"{dt.datetime.now().isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8"
    )


def repo_is_private() -> bool | None:
    """True if private (anonymous 404), False if public (200), None if unknown."""
    url = f"https://api.github.com/repos/{OWNER_REPO}"
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return False if r.status == 200 else None
    except urllib.error.HTTPError as e:
        return True if e.code == 404 else None
    except (urllib.error.URLError, TimeoutError):
        return None


def changed_paths() -> list[str]:
    out = git("status", "--porcelain").stdout.splitlines()
    return [line[3:].strip().strip('"') for line in out if line.strip()]


def looks_secret(path: str) -> bool:
    p = path.replace("\\", "/")
    return any(re.search(pat, p) for pat in SECRET_PATTERNS)


def staged_secret_hits() -> list[str]:
    """Files whose ADDED lines look like credential values (values are never logged)."""
    diff = git("diff", "--cached", "-U0", "--no-color").stdout
    hits: list[str] = []
    current = ""
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
        elif (line.startswith("+") and not line.startswith("+++")
              and SECRET_CONTENT.search(line)):
            hits.append(current)
    return sorted(set(hits))


def sync_once() -> None:
    paths = changed_paths()
    if not paths:
        return
    bad = [p for p in paths if looks_secret(p)]
    if bad:
        log(f"BLOCKED: secret-like paths changed, not committing: {bad}")
        return
    git("add", "-A")
    staged = git("diff", "--cached", "--name-only").stdout.split()
    bad = [p for p in staged if looks_secret(p)]
    if bad:
        git("reset", "-q")
        log(f"BLOCKED: secret-like paths staged, unstaged them: {bad}")
        return
    if not staged:
        return
    hits = staged_secret_hits()
    if hits:
        git("reset", "-q")
        log(f"BLOCKED: credential-like content in {hits}; nothing committed (values not logged)")
        return
    preview = ", ".join(staged[:5]) + (f" (+{len(staged) - 5} more)" if len(staged) > 5 else "")
    res = git("commit", "-q", "-m", f"auto-sync: {preview}")
    if res.returncode != 0:
        log(f"commit failed: {res.stderr.strip()}")
        return
    privacy = repo_is_private()
    if privacy is not True:
        state = "PUBLIC" if privacy is False else "UNKNOWN (offline?)"
        log(f"committed locally; push SKIPPED because repo visibility is {state}")
        return
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "main"
    push = git("push", "-q", "-u", "origin", branch)
    if push.returncode == 0:
        log(f"pushed {len(staged)} file(s): {preview}")
    else:
        log(f"push failed: {push.stderr.strip()}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=int, default=15, help="seconds between checks")
    ap.add_argument("--settle", type=int, default=10, help="seconds a change must be stable")
    args = ap.parse_args()
    if args.once:
        sync_once()
        return 0
    log(f"autosync started (interval={args.interval}s, settle={args.settle}s)")
    last_snapshot: str | None = None
    stable_since = time.monotonic()
    while True:
        snapshot = git("status", "--porcelain").stdout
        now = time.monotonic()
        if snapshot != last_snapshot:
            last_snapshot, stable_since = snapshot, now
        elif snapshot and now - stable_since >= args.settle:
            sync_once()
            last_snapshot = git("status", "--porcelain").stdout
        time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
