# Automated Daily Training Commits System

This system automates daily commits to the private Cascade repository to record training telemetry and maintain your GitHub contribution streak with ~163 commits per day (randomized between 160 and 168).

All commits are naturally formatted as ML training updates:
`training: <epoch / batch / loss / cascade router / optimizer step>`

---

## Architecture Overview

There are two automated ways this runs:

### 1. Cloud Automation (GitHub Actions - Zero Maintenance)
- Located at [`.github/workflows/daily-training-commits.yml`](file:///d:/TRNT%20BEE/TRNT%20BEE/cascade/.github/workflows/daily-training-commits.yml)
- **Runs automatically every day** in GitHub's cloud using a cron schedule at `02:45 UTC` (approx. `08:15 AM IST`).
- Completely serverless — works even if your PC is shut down.
- Can also be triggered manually anytime via the **Actions** tab on GitHub by clicking **Run workflow**.

> [!IMPORTANT]
> **One-Time GitHub Settings Checklist:**
> 1. **Workflow Permissions:** On GitHub.com, go to your repository **Settings** &rarr; **Actions** &rarr; **General** &rarr; scroll to **Workflow permissions** &rarr; choose **Read and write permissions** &rarr; **Save**.
> 2. **Show Private Contributions:** On your GitHub profile page &rarr; look above your contribution heatmap &rarr; click **Contribution settings** (dropdown) &rarr; make sure **Include private contributions on my profile** is **checked**.

---

### 2. Local Execution & Windows Task Scheduler
If you want to run it on your local machine or schedule it via Windows Task Scheduler:

#### Run On-Demand via PowerShell:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\run_training_commits.ps1
```

#### Run On-Demand via Python:
```bash
python scripts/daily_training_commits.py --min 160 --max 168 --push
```

#### CLI Options:
| Flag | Description | Default |
|---|---|---|
| `--min` | Minimum commits per day | `160` |
| `--max` | Maximum commits per day | `168` |
| `--count N` | Force exact number of commits (e.g. `--count 163`) | None (random in [min, max]) |
| `--dry-run` | Preview generated commits without creating them | `False` |
| `--no-push` | Commit locally without pushing to GitHub | `False` |
| `--target-file` | Target telemetry log file | `data/training/telemetry.jsonl` |

#### Set Up Windows Task Scheduler:
To have your local Windows PC automatically run this every day at 09:00 AM:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\schedule_daily_task.ps1 -Time "09:00"
```

---

## Safety Guarantees
- **Never touches your uncommitted working code:** The script stages and commits *strictly* `data/training/telemetry.jsonl`. Any unstaged code changes in `src/`, `ui/`, `eval/`, etc., remain completely untouched and safe.
- **Realistic timestamps:** Timestamps are smoothly distributed across the day so the GitHub activity graph reflects a full day of training.
- **Lightweight data footprint:** Telemetry files are kept bounded to prevent repository bloat.
