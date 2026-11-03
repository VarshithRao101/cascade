# CASCADE — Project Context (read first, every session)

Next, read [docs/00_INDEX.md](docs/00_INDEX.md). For the conversation history so far, read [docs/20_SESSION_LOG.md](docs/20_SESSION_LOG.md).

## What this project is
CASCADE is a risk-controlled orchestration layer for LLMs. It scores each query 0–10, routes it to the cheapest adequate executor (rules, solver, local model, mid API model, or strong API model), verifies the answer, escalates when needed, and keeps answers concise. Its purpose is **research + patent first, product second**.

**Lead novelty (N5): Self-Healing Risk Certificates.** The error guarantee is split into cells. A cell is revoked automatically whenever something changes: a model swap, a verifier change, a router self-update, or drift. Traffic in a revoked cell is routed one tier up, so quality never silently degrades and cost absorbs the uncertainty. Recertification costs labels in proportion to how many answers actually changed.
**Enablers:**
- N1: verifier-aware, tier-conditional certificate
- N2: session-level hysteresis switching
- N3: a single calibration lattice across executors
- N4: brevity with a risk guarantee

The details are in [docs/03_NOVELTY.md](docs/03_NOVELTY.md).

## Deliverables
1. A pip-installable Python package (`certcascade`, CLI `cascade`) that runs against API models or local models (Ollama/vLLM on the lab GPU).
2. An OpenAI-compatible endpoint (`model="cascade"`).
3. An MCP server, so Claude Code, Antigravity, and other agents can call CASCADE.
4. A local animated chat UI in a gold/black/gray theme. The user pastes an API key there and every request goes through CASCADE.

## Current status
- 2026-10-02: novelty search done; N1–N5 approved; all planning docs written.
- 2026-10-02: **Phase P0 COMPLETE** (smoke suite + real server verified).
- 2026-10-02: **Phase P1 CODE-COMPLETE**.
- 2026-10-02: **Phase P2 COMPLETE on mock labels**: estimator, certified calibration, Setup D-lite.
- 2026-10-02: **Phase P3 COMPLETE on mock labels** (125 tests): length classes, truncation guard, completeness, N4 certified brevity. Real-model run waits for aggregator details + key; P4 waits for "next".
- 2026-10-02: motapis provider connected (D-038…D-040); real labels wait for the owner's approval code (pilot `9887b389`, full `5313727b`).
- 2026-10-02: **Phase P4 COMPLETE on mock labels + controlled simulation** (170 tests): real verifiers, blind-spot audits, N1 end-to-end certificate, verify-and-escalate pipeline, X-N1 evaluation. P5 waits for "next".
- 2026-10-02: **Phase P5 COMPLETE on mock labels + synthetic sessions** (209 tests): pre-filter, session hysteresis (N2) with a session-level certificate, break-even gates, workspace reuse. P6 (N5) waits for "next".
- 2026-10-03: **Phase P6 (N5) COMPLETE on the mock world + synthetic change events** (240 tests): fingerprints/probes, change bus, localized revocation, fail-safe map, replay + carry-over recertification, audits + e-process, gated updates, E1-E6 stream experiments. P7 waits for "next".
- 2026-10-03: **Phase P7 COMPLETE** (248 tests): MCP server (`cascade mcp`), all UI screens, packaging 0.1.0 (fresh-venv install verified), doctor. P8 (Stage B, lab GPU) waits for "next" + GPU details.
- 2026-10-07: **Real-label results final** (11,750 labels; D-085..D-096): all 3 families CERTIFIED; validation 91.0% at $0.98/1k vs strong-only 91.0% at $3.77 (74% cheaper); 0/20 re-split exceedances. Release candidate 0.2.0 (357 tests). Served as setup D since D-097 (the main world's 10 cells are REVOKED since 2026-10-19, D-113: served traffic falls back to the strongest until a recalibration).
- 2026-10-20: **Frozen test done on 2 providers** (75% and 61% cheaper, excess 1.4% and 1.5% <= 5%); **real provider model swap caught and recertified** (D-112..D-116); patent disclosure v3 final (D-117).
- 2026-10-31: **Hard-benchmark labels (plan 36ffe16f) run in GitHub Actions** (D-122): workflow `hard-labels`, state + PROGRESS.md on private branch `data-hard-b`; needs repo secret `CASCADE_XKIRO_KEY` (set 2026-10-31 via `scripts/push_github_secrets.py`).
- 2026-10-31: **Nightly free test chain in GitHub Actions** (D-123): workflow `nightly-tests` (22 steps), test data on private branch `data-testworld`.
- 2026-11-03: **N2 switch matrix measured on CoQA** (D-126: drift down 2.0%, up 3.3%). **All cloud jobs and tests PAUSED by the owner** (D-127, D-130; the hard_B judge was resumed for a few hours (D-128) and paused again for the paper v3 work; D-129 fixed two freezes of that run: schedule/push triggers off, manual runs only; local CASCADE tasks disabled). Fixed: judge resume approval code, queue marking N4 done at 60%, missing estimator in cloud follow-ups, monitor console kills. Waiting: owner restart order (judge 5,595 left, N4 12,644 left, hard_A needs MotAPI quota).
- 2026-11-04: **Hard suite evaluated** (D-131: all 3 families certified, valid where pooled/CRC broke; only 3% cheaper, symmetric-pruning ablation 0.58 cost, post hoc). **Paper v3** in `D:\TRNT BEE\publications'` (9 pages, IEEE two-column; sources `paper/src/build_paper_v3.js`); v2 in the Recycle Bin.
- Workflow (D-022): split each phase into parts, test each part, run an end-of-phase check, then **stop and wait for "next"**.
- Every change auto-pushes to the private repo via `scripts/autosync.py` (start: `scripts/start-autosync.ps1`). It only pushes while the repo is private.
- **At the start of every session, check that the watcher is running** (a `pythonw` process with `autosync` in its command line) and restart it if not. It stops when the app session restarts (seen 2026-10-02).

## How to run
- venv: `.venv` (Python 3.13). Install: `.venv/Scripts/python -m pip install -e ".[dev]"`
- Tests: `.venv/Scripts/python -m pytest`. Lint: `.venv/Scripts/ruff check src tests eval`
- Cloud: labels `hard-labels` workflow (progress: `PROGRESS.md` on branch `data-hard-b`); tests `nightly-tests` workflow (`scripts/cloud_test_chain.sh`). Keys to GitHub: `scripts/push_github_secrets.py` (owner runs it).
- Smoke: `.venv/Scripts/cascade eval --suite smoke`. Server + UI: `.venv/Scripts/cascade serve` (http://127.0.0.1:8787)
- Data: `cascade data status`. Labels: `cascade labels --dry-run`, then `--approve <code>`. Baselines: `cascade baselines`
- Verifiers (N1): `cascade verify-labels` (judge calls paid: `--dry-run`, then `--approve`), then `cascade calibrate` (also audits + pairing), `cascade audit-verifiers`, `cascade evaluate-n1`, `cascade simulate-n1`
- Calibrate: `cascade calibrate` (routing + N1 verify/escalate + N4 length + N2 sessions + break-even; writes `runs/artifacts/`). Sessions/gates: `cascade evaluate-n2`, `cascade evaluate-gates` Evaluate: `cascade evaluate-d`, `cascade evaluate-length`. Length labels: `cascade labels-length`. Mock sandbox config: `runs/mockcheck/config` (setup D)
- N5: `cascade check-changes [--probe]`, `cascade recertify <executor>` (mock only until a paid dry-run path exists), `cascade propose-update --shift X`, `cascade n5-stream` (mock world). Experiment worlds: copy `runs/mockcheck` (own db + artifacts) before changing models
- MCP: `cascade mcp [--config-dir DIR]`; demo `python eval/runners/mcp_demo.py --config-dir runs/mockcheck/config`. Doctor: `cascade doctor [--offline]`. Wheel: `pip wheel . --no-deps -w dist`
- Artifacts are per world (D-061): mock world = `runs/mockcheck/artifacts`; real config = `runs/artifacts` (empty until a real `cascade calibrate`)
- UI dev: `cd ui && npm run dev` (proxies to :8787); `npm run build` writes into `src/certcascade/server/static`

## Hard rules (never break)
- Never claim savings, accuracy, novelty, or energy without measuring them. Label estimates. Report negative results.
- Count every cost: router, estimator, verifier, retries, escalations, history re-sending, cache loss, and energy.
- Never read, print, or commit `.env` files or keys. Keys come from env/keyring only.
- Keep the repo **private** until a patent attorney clears public release ([docs/17_IP_AND_PUBLICATION.md](docs/17_IP_AND_PUBLICATION.md)).
- Every novelty component sits behind an ablation flag and must show a measured gain, or it gets cut.
- Freeze test sets before any tuning. Tune on validation only.
- There is no API budget cap, but the ledger is mandatory. Do a dry-run cost estimate and ask the user before long or paid jobs.
- Never hardcode model names. They come from `config/models.yaml`.
- Run model-written code only through the isolated runner ([docs/22_SECURITY_AND_KEYS.md](docs/22_SECURITY_AND_KEYS.md)).
- When a decision changes, update [docs/15_DECISIONS.md](docs/15_DECISIONS.md) and the affected docs in the same step.

## Environment
- Dev laptop: Windows 11, Microsoft Store Python 3.13.13 (`.venv`), NVIDIA RTX 3050 Laptop with 4 GB, no Docker. Git remote: private github.com/VarshithRao101/cascade (no `gh` CLI; git auth via credential manager works).
- Lab GPU: specs not yet known ([docs/19_OPEN_QUESTIONS.md](docs/19_OPEN_QUESTIONS.md)).
- API access: a third-party aggregator key with many models. The user will provide it after the build.

## The user
- Owner of the project, aiming for a patent and a paper.
- Prefers planning before building, and reusing existing open-source work (about 70% pulled) over writing from scratch.
- Will contact original authors personally for attribution.
- Wants concise answers unless the problem is hard.
