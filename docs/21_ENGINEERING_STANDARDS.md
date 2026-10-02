# 21 — Engineering Standards

## Code structure
- `src/` layout; import name `certcascade` (CLI command `cascade`). Respect the layering in [07](07_BACKEND_ARCHITECTURE.md) §1: `core` imports nothing project-internal; domain services never import adapters directly.
- One responsibility per module. Keep functions short. Prefer pure functions in `calibration/` and `certificate/` so they are testable without I/O.
- Constructor injection of interfaces (executors, verifiers, stores). No global singletons except config loading at the entry points.
- Never hardcode model names, prices, ε/δ, or thresholds. They come from config or calibrated artifacts.

## Style and tooling
- Python 3.13 venv (D-011); full type hints; `pyright` (strict for `core/`, `calibration/`, `certificate/`).
- `ruff` for lint + format (line length 100).
- pydantic v2 models for every boundary type and config.
- Naming: modules `snake_case`, classes `PascalCase`, constants `UPPER_SNAKE`. Cell ids are formatted `task|executor|verifier|band[|L][|σ]`.
- Comments explain *why*, not *what*. Each statistical function's docstring cites the doc section (e.g. "See docs/08 §3").

## Testing
- `pytest`. Unit tests are deterministic (seeded mock executors and verifiers, no network).
- Statistical code is tested against **synthetic data with known truth**:
  - coverage/validity checks over many simulated draws (e.g. the certified-cell violation rate is ≤ δ within a tolerance);
  - carry-over exactness: Lemma B property tests;
  - e-process false-alarm rate ≤ α on stationary streams.
- Integration tests: the endpoint with an OpenAI SDK client; the MCP server with an MCP test client; ledger reconciliation (SQLite total = JSONL total).
- Any test that touches paid APIs is marked `@pytest.mark.paid` and skipped by default.
- Coverage target: ≥ 85% for `calibration/`, `certificate/`, `ledger/`, `acceptance/` (TARGET).

## Experiments and reproducibility
- Every run has a `run_id`. It snapshots config, flags, prices version, model fingerprints, prompt-template hashes, git commit, seeds, and split hashes into `runs/<run_id>/meta.json`.
- Test sets are frozen (`SPLITS.lock`); tuning reads validation only.
- Paid runs: dry-run estimate → owner approval → run → report.
- No result goes into docs or the paper without a run id.

## Logging
- Structured JSON logs. No secrets in logs, ever. Prompts and answers are logged locally only (privacy note in [22](22_SECURITY_AND_KEYS.md)).
- Trace events (UI contract in [09](09_UI_SPEC.md) §8) come from the pipeline, not from the UI.

## Git
- Private repo, no remote until IP clearance.
- Small commits, imperative messages, attribution trailer per the session's attribution instructions.
- Docs are updated in the same commit as the behavior change they describe.

## Definition of done (per task)
Code + tests + docs updated + ledger/trace still reconcile + the numbers reported, with no adjectives.
