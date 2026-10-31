# Cloud run: hard-benchmark labels on provider B (2026-10-25)

**Superseded 2026-10-31 by D-122:** the provider-B label run now runs in GitHub Actions
(`.github/workflows/hard-labels.yml`), with state on the private branch `data-hard-b`
(`PROGRESS.md` there, or the Actions run summary, shows progress). The steps below are kept
for a manual Claude cloud session.

The owner moved this work to a Claude Code cloud session so the laptop can be off. Keys are
NOT in the repo: the owner sets them as environment variables in the cloud environment
settings. Never print or commit them.

## Needed environment variables (names only)
- `CASCADE_XKIRO_KEY` (required), `CASCADE_XKIRO_KEY_2` (optional, teammate's key)

## Setup (once per cloud machine)
```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
python -c "from certcascade.evalkit.datasets import HARD, pull; [pull(n) for n in HARD]"
python -c "from certcascade.evalkit.datasets import HARD, load_split; print({n: len(load_split(n, 'calibration')) for n in HARD})"
```
The second command checks the re-pulled items against the frozen `data/SPLITS.lock` (it raises
if they differ). Expected calibration sizes after exclusions: omnimath 222, olympiadbench 143,
supergpqa 330, codecontests ~120.

## World
`config/worlds/hard_B` (xKiro ladder; DB at `runs/hard_B/cascade.db`). The mid model t2a
(mistral-large-4) is paid-only on the free plan since 2026-10-25, so runs use
`--executors t1a,t1b,t3a`.

## Owner approvals (2026-10-25)
1. Pilot: train + calibration, `--limit 8`, 3 executors (approved).
2. Then the FULL provider-B run on the free tier (approved): all four splits train, audit,
   calibration, validation; then the frozen test with `--final-test`.
Every run: dry-run first, then `--approve <code>` with the code it prints. Provider A
(config/worlds/hard_A, MotAPI) waits: all keys were out of quota on 2026-10-25.

```bash
D=omnimath,olympiadbench,supergpqa,codecontests
cascade labels --config-dir config/worlds/hard_B --datasets $D --splits train,audit,calibration,validation --executors t1a,t1b,t3a --dry-run
cascade labels --config-dir config/worlds/hard_B --datasets $D --splits train,audit,calibration,validation --executors t1a,t1b,t3a --approve <code> --workers 6 --detached
```
Runs are resumable: re-running the same command skips finished labels.

## After the labels
verify-labels (free checks) -> calibrate -> evaluate-n1 (validation, then --final-test) ->
paper v3 in `paper/src` (build: `node build_paper_v2.js`, needs `npm i docx@9.10.0`).
Report progress = labels per executor and accuracy:
`python -c "import sqlite3;c=sqlite3.connect('runs/hard_B/cascade.db');print(c.execute('select executor_id,count(*),avg(correct) from labels group by 1').fetchall())"`
