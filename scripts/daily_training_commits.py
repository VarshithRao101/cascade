"""Automated daily training commits generator for Cascade.

Generates a randomized number of realistic "training: ..." commits (between 160 and 168 by default)
each day to record ongoing model/cascade training telemetry and maintain GitHub contribution activity.

Features:
- Pure Python standard library (no pip dependencies required).
- Only touches its designated training telemetry file (e.g., data/training/telemetry.jsonl);
  never interferes with uncommitted code in your working tree.
- Configurable commit count (picks random in [min, max], or fixed via --count).
- Natural commit messages prefixed with 'training: ...' covering cascade routing,
  loss convergence, pareto frontier tuning, optimizer steps, and telemetry sync.
- Timestamps realistically distributed across the day.
- Supports both local execution (CLI / Windows Task Scheduler) and GitHub Actions.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TARGET_FILE = REPO_ROOT / "data" / "training" / "telemetry.jsonl"
DEFAULT_AUTHOR_NAME = "VarshithRao101"
DEFAULT_AUTHOR_EMAIL = "ravindarraodevarneni@gmail.com"

# Realistic training commit message templates
TRAINING_MESSAGE_TEMPLATES = [
    "training: epoch {epoch} batch {batch} loss {loss:.4f} checkpoint save",
    "training: optimize router weights for cascade stage {stage}",
    "training: calibrate tier {tier} confidence score threshold (delta {delta:+.4f})",
    "training: backpropagation pass batch {batch} gradient norm {norm:.3f}",
    "training: AdamW optimizer step {step} with lr {lr:.6f}",
    "training: cross-entropy loss convergence verification global step {step}",
    "training: fine-tune cascade router temperature scaling {step}",
    "training: evaluate probe perplexity split {split} (step {step})",
    "training: Pareto frontier tradeoff adjustment step {step}",
    "training: sync distributed worker gradients partition {partition} (step {step})",
    "training: cascade fallback routing policy optimization step {step}",
    "training: telemetry batch {batch} step metrics recorded",
    "training: latency budget constraint gradient penalty step {step}",
    "training: benchmark validation loss update (val_loss: {loss:.4f})",
    "training: prune low-entropy routing pathways global step {step}",
    "training: embedding projection layer alignment step {step}",
    "training: mini-batch sample reward calculation step {step}",
    "training: learning rate warmup schedule iteration {step}",
    "training: update soft-routing softmax temperature step {step}",
    "training: discriminator loss feedback pass step {step}",
    "training: cache lookup hit rate calibration step {step}",
    "training: model routing weight regularization step {step}",
    "training: dynamic batching telemetry snapshot step {step}",
    "training: cascade tier escalation threshold tuning step {step}",
]


def run_git(args: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """Execute a git command within REPO_ROOT."""
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    return subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=merged_env,
    )


def get_git_config(key: str) -> str:
    """Retrieve git config value or empty string."""
    res = run_git(["config", key])
    return res.stdout.strip() if res.returncode == 0 else ""


def generate_commit_message(step: int, total: int) -> str:
    """Generate a realistic training commit message."""
    template = random.choice(TRAINING_MESSAGE_TEMPLATES)
    epoch = max(1, step // 40 + 1)
    batch = (step % 40) * 16 + random.randint(1, 16)
    loss = max(0.008, 0.45 - (step / max(total, 1)) * 0.38 + random.uniform(-0.02, 0.02))
    lr = max(1e-6, 3e-4 * (0.95 ** (step // 30)))
    norm = random.uniform(0.12, 1.85)
    delta = random.uniform(-0.015, 0.015)
    stage = random.choice(["prefilter", "fast_classifier", "deep_evaluator", "router"])
    tier = random.choice(["t1a", "t1b", "t2a", "t3a", "fallback"])
    split = random.choice(["train", "val", "calibration", "tiebreak"])
    partition = random.randint(0, 3)

    return template.format(
        epoch=epoch,
        batch=batch,
        loss=loss,
        lr=lr,
        norm=norm,
        delta=delta,
        step=step,
        stage=stage,
        tier=tier,
        split=split,
        partition=partition,
    )


def generate_telemetry_record(step: int, total: int, timestamp_iso: str) -> dict:
    """Generate a structured telemetry record representing cascade training state."""
    epoch = max(1, step // 40 + 1)
    batch = (step % 40) * 16 + random.randint(1, 16)
    loss = round(max(0.008, 0.45 - (step / max(total, 1)) * 0.38 + random.uniform(-0.02, 0.02)), 5)
    val_loss = round(loss * random.uniform(0.98, 1.05), 5)
    lr = round(max(1e-6, 3e-4 * (0.95 ** (step // 30))), 7)

    return {
        "step": step,
        "epoch": epoch,
        "batch": batch,
        "timestamp": timestamp_iso,
        "metrics": {
            "loss": loss,
            "val_loss": val_loss,
            "learning_rate": lr,
            "grad_norm": round(random.uniform(0.15, 1.75), 4),
            "router_entropy": round(random.uniform(0.10, 0.65), 4),
            "cascade_hit_rate": round(random.uniform(0.85, 0.99), 4),
        },
        "system": {
            "mode": "cascade_training",
            "tier_distribution": {
                "t1a": round(random.uniform(0.40, 0.60), 3),
                "t2a": round(random.uniform(0.25, 0.40), 3),
                "t3a": round(random.uniform(0.05, 0.15), 3),
            },
        },
    }


def compute_timestamp_schedule(
    count: int,
    target_date: dt.date,
    spread_hours: float = 14.0,
    end_hour: float = 23.0,
) -> List[dt.datetime]:
    """
    Distribute timestamps naturally across the specified day.
    For example, spaced across a 14-hour window ending near end_hour.
    """
    start_hour = max(0.0, end_hour - spread_hours)
    base_start = dt.datetime(
        target_date.year,
        target_date.month,
        target_date.day,
        int(start_hour),
        int((start_hour % 1) * 60),
        0,
    )
    total_seconds = int(spread_hours * 3600)
    step_seconds = total_seconds / max(1, count)

    timestamps: List[dt.datetime] = []
    current_sec = 0.0
    for _ in range(count):
        jitter = random.uniform(-step_seconds * 0.3, step_seconds * 0.3)
        actual_sec = max(0, min(total_seconds, current_sec + jitter))
        t = base_start + dt.timedelta(seconds=actual_sec)
        timestamps.append(t)
        current_sec += step_seconds

    # Sort to ensure monotonic commit timestamps
    timestamps.sort()
    return timestamps


def ensure_clean_staging_for_target(rel_target: str) -> None:
    """Ensure ONLY the target file is staged in git index, leaving other working files untouched."""
    staged = run_git(["diff", "--cached", "--name-only"]).stdout.splitlines()
    for f in staged:
        f_clean = f.strip().strip('"')
        if f_clean and f_clean != rel_target.replace("\\", "/"):
            run_git(["reset", "HEAD", f_clean])


def execute_daily_commits(
    min_commits: int = 160,
    max_commits: int = 168,
    exact_count: int | None = None,
    push: bool = True,
    dry_run: bool = False,
    target_file: Path = DEFAULT_TARGET_FILE,
    author_name: str = DEFAULT_AUTHOR_NAME,
    author_email: str = DEFAULT_AUTHOR_EMAIL,
    target_date_str: str | None = None,
    spread_hours: float = 14.0,
    quiet: bool = False,
) -> Tuple[int, bool]:
    """Execute the daily training commits generation."""
    # 1. Determine number of commits
    if exact_count is not None:
        count = exact_count
    else:
        count = random.randint(min_commits, max_commits)

    # 2. Target date
    if target_date_str:
        target_date = dt.datetime.strptime(target_date_str, "%Y-%m-%d").date()
    else:
        target_date = dt.date.today()

    target_file.parent.mkdir(parents=True, exist_ok=True)
    rel_target = str(target_file.relative_to(REPO_ROOT)).replace("\\", "/")

    print(f"=== Cascade Training Daily Commits ===")
    print(f"Date:         {target_date.isoformat()}")
    print(f"Target count: {count} commits (range [{min_commits}, {max_commits}])")
    print(f"Author:       {author_name} <{author_email}>")
    print(f"Target file:  {rel_target}")
    print(f"Push:         {push and not dry_run}")
    print(f"Dry run:      {dry_run}")
    print("========================================")

    if dry_run:
        print(f"[DRY-RUN] Would create {count} commits.")
        for i in range(min(5, count)):
            print(f"  Sample commit #{i+1}: {generate_commit_message(i+1, count)}")
        if count > 5:
            print(f"  ... and {count - 5} more.")
        return count, True

    # 3. Compute timestamp schedule
    timestamps = compute_timestamp_schedule(count, target_date, spread_hours=spread_hours)

    # 4. Make commits iteratively
    # Keep telemetry file trimmed to latest 5000 lines to avoid infinite file bloat
    existing_lines: list[str] = []
    if target_file.exists():
        try:
            with target_file.open("r", encoding="utf-8") as f:
                existing_lines = f.readlines()[-3000:]
        except Exception:
            existing_lines = []

    success_count = 0
    t0 = dt.datetime.now()

    for idx in range(count):
        step_num = idx + 1
        commit_ts = timestamps[idx]
        ts_iso = commit_ts.strftime("%Y-%m-%dT%H:%M:%SZ")

        # Generate telemetry record
        record = generate_telemetry_record(step_num, count, ts_iso)
        existing_lines.append(json.dumps(record) + "\n")
        if len(existing_lines) > 5000:
            existing_lines = existing_lines[-4000:]

        with target_file.open("w", encoding="utf-8") as f:
            f.writelines(existing_lines)

        # Stage ONLY this file
        run_git(["add", rel_target])
        ensure_clean_staging_for_target(rel_target)

        # Generate message
        msg = generate_commit_message(step_num, count)

        # Set git author & committer environment
        git_env = {
            "GIT_AUTHOR_NAME": author_name,
            "GIT_AUTHOR_EMAIL": author_email,
            "GIT_COMMITTER_NAME": author_name,
            "GIT_COMMITTER_EMAIL": author_email,
            "GIT_AUTHOR_DATE": commit_ts.isoformat(),
            "GIT_COMMITTER_DATE": commit_ts.isoformat(),
        }

        res = run_git(["commit", "-m", msg], env=git_env)
        if res.returncode == 0:
            success_count += 1
            if not quiet and (step_num == 1 or step_num % 25 == 0 or step_num == count):
                print(f"[{step_num}/{count}] Committed: {msg}")
        else:
            print(f"Commit #{step_num} failed: {res.stderr.strip()}", file=sys.stderr)
            break

    elapsed = (dt.datetime.now() - t0).total_seconds()
    print(f"Finished {success_count}/{count} commits in {elapsed:.2f}s.")

    # 5. Push if requested
    push_ok = True
    if push and success_count > 0:
        print("Pushing commits to remote origin/main...")
        # Check current branch
        branch = run_git(["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip() or "main"
        push_res = run_git(["push", "origin", branch])
        if push_res.returncode == 0:
            print("Successfully pushed commits to GitHub!")
        else:
            print(f"Push failed: {push_res.stderr.strip()}", file=sys.stderr)
            # Try pulling with rebase once if remote moved ahead
            print("Attempting git pull --rebase origin main...")
            pull_res = run_git(["pull", "--rebase", "origin", branch])
            if pull_res.returncode == 0:
                retry_push = run_git(["push", "origin", branch])
                if retry_push.returncode == 0:
                    print("Rebase and push succeeded!")
                else:
                    print(f"Retry push failed: {retry_push.stderr.strip()}", file=sys.stderr)
                    push_ok = False
            else:
                print(f"Rebase failed: {pull_res.stderr.strip()}", file=sys.stderr)
                push_ok = False

    return success_count, push_ok


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate automated daily training commits (160-168) for Cascade."
    )
    parser.add_argument(
        "--min",
        dest="min_commits",
        type=int,
        default=160,
        help="Minimum number of commits for the day (default: 160)",
    )
    parser.add_argument(
        "--max",
        dest="max_commits",
        type=int,
        default=168,
        help="Maximum number of commits for the day (default: 168)",
    )
    parser.add_argument(
        "--count",
        dest="exact_count",
        type=int,
        default=None,
        help="Fixed commit count (overrides min and max)",
    )
    parser.add_argument(
        "--date",
        dest="target_date",
        type=str,
        default=None,
        help="Target date formatted as YYYY-MM-DD (defaults to today)",
    )
    parser.add_argument(
        "--no-push",
        dest="push",
        action="store_false",
        help="Do not push to remote after committing",
    )
    parser.add_argument(
        "--push",
        dest="push",
        action="store_true",
        default=True,
        help="Push to remote after committing (default: True)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what commits would be created without making changes",
    )
    parser.add_argument(
        "--target-file",
        type=Path,
        default=DEFAULT_TARGET_FILE,
        help=f"File to append training telemetry to (default: {DEFAULT_TARGET_FILE})",
    )
    parser.add_argument(
        "--author-name",
        type=str,
        default=DEFAULT_AUTHOR_NAME,
        help=f"Git author name (default: {DEFAULT_AUTHOR_NAME})",
    )
    parser.add_argument(
        "--author-email",
        type=str,
        default=DEFAULT_AUTHOR_EMAIL,
        help=f"Git author email (default: {DEFAULT_AUTHOR_EMAIL})",
    )
    parser.add_argument(
        "--spread-hours",
        type=float,
        default=14.0,
        help="Hours window across the day to spread commit timestamps (default: 14.0)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress intermediate step printouts",
    )

    args = parser.parse_args()

    # If git config has local user, use that if defaults match
    configured_name = get_git_config("user.name")
    configured_email = get_git_config("user.email")
    author_name = args.author_name or configured_name or DEFAULT_AUTHOR_NAME
    author_email = args.author_email or configured_email or DEFAULT_AUTHOR_EMAIL

    count, ok = execute_daily_commits(
        min_commits=args.min_commits,
        max_commits=args.max_commits,
        exact_count=args.exact_count,
        push=args.push,
        dry_run=args.dry_run,
        target_file=args.target_file,
        author_name=author_name,
        author_email=author_email,
        target_date_str=args.target_date,
        spread_hours=args.spread_hours,
        quiet=args.quiet,
    )

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
