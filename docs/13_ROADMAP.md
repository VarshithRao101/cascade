# 13 — Roadmap

**Current position: P0 COMPLETE (2026-10-02). Next: P1, waiting for the owner's "next".**

Workflow (D-022): parts → test each part → end-of-phase check → wait for "next".

Two tracks run in parallel:
- the **research track** (P0–P9);
- the **product track** (U0–U3), which reuses the same backend.

Every phase ends with a numbers-first report and owner approval.

## Research track
| Phase | Goal | Key tasks | Done when | Novelty |
|---|---|---|---|---|
| **P0** Scaffold | Runnable skeleton, zero cost | git init (private), venv 3.11/3.12, pyproject, config loader + schemas, core types/interfaces, MockExecutor/MockVerifier, ledger (SQLite + JSONL), cell-registry skeleton, Baseline-A pipeline on mock, OpenAI-compatible endpoint skeleton, CLI skeleton, 20-query smoke test | `cascade eval --suite smoke` runs 20 mock queries, writes a reconciled ledger, prints an itemized table; `pytest` green | — |
| **P1** Real baselines + labels | Real numbers for A, A0, B | LiteLLM adapter (aggregator + Ollama), prices.yaml, dry-run estimator, dataset loaders + frozen splits, label collection on all executors, RouteLLM baseline | Reproducible table A/A0/B with CIs; label matrix stored | data for all |
| **P2** Estimator + calibration | Score + cells + certificates | Estimator (embeddings + heads: s, u, task, L, severity), boundaries + sub-tiers, LTT exact-binomial engine, cells, pooling, margin rule, D-lite | Certified cells on validation; repeated re-split validity check ≤ δ | **N3 base**, cell registry |
| **P3** Concise | Brevity with a guarantee | Style profiles, pre-prompt, truncation guard, completeness checker, length cells | Zero truncated outputs; accuracy per length class; ε_len certified | **N4** |
| **P4** Verifiers | Blind-spot-aware acceptance | SymPy, sandboxed tests, retrieval support, agreement, judge; audit β/φ per (tier, verifier, band); pairing; acceptance rule; bounded escalation | β table; X-N1 shows naive cascades violate ε while N1 holds (or an honest negative) | **N1** |
| **P5** Session + workspace + break-even | Multi-turn and overhead | Session state, switch matrix, hysteresis, handoff summary, compaction; workspace with trust levels; S3a/S3b | X-N2 table vs MTRouter / pinned; break-even ablation | **N2**, H1, H5 |
| **P6** Self-healing certificates | Lead novelty | Fingerprint probes, change-event bus, revocation, fail-safe routing, replay + equivalence + carry-over, targeted audits, e-process monitor, gated strategy memory | E0–E6 results: violation-window rate ≤ δ, labels per recert vs full, detection delay | **N5** |
| **P7** Integration hardening | Product meets research | MCP server complete, UI complete, packaging, `cascade doctor` | Claude Code demo via MCP; fresh-machine install test | — |
| **P8** Stage B (lab GPU) | Local models + energy | vLLM/Ollama on the lab GPU, NVML sampling, recertify (an N5 event), rerun suites | Energy per correct answer MEASURED; Stage A vs B comparison | N5 in the wild |
| **P9** Paper + IP | Final | All ablations, failure-mining report, figures, paper draft, invention disclosure → attorney | Draft + disclosure delivered; claim ledger updated | all |

## Product track
| Step | Goal | Done when |
|---|---|---|
| U0 (with P0) | UI skeleton: theme tokens, chat screen on the mock backend, SSE trace stub | Mock chat with animated Route Rail |
| U1 (with P2) | Score Dial, tier chips, certificate badge, cost ticker on real traces | Live trace for real queries |
| U2 (with P4–P5) | Route Inspector complete, Certificates grid, Ledger dashboard, Models & Tiers form, key onboarding | All screens functional |
| U3 (with P7) | MCP connector + Claude Code demo; packaging (UI inside wheel); optional Tauri wrapper | The scripted demo passes on a fresh machine |

## Dependencies
```mermaid
flowchart LR
  P0 --> P1 --> P2 --> P3
  P2 --> P4 --> P5 --> P6 --> P7 --> P8 --> P9
  P3 --> P6
  U0 --> U1 --> U2 --> U3
  P0 -.-> U0
  P2 -.-> U1
  P5 -.-> U2
  P7 -.-> U3
```

## Phase P0: detailed task list (ready to start on approval)
1. `git init`, `.gitignore` (`.env`, `runs/`, `*.db`, `node_modules/`, `__pycache__/`), first commit of the docs. This gives a dated record for IP.
2. Create a Python 3.11 or 3.12 venv (needs the owner's OK on the version, see 19); `pyproject.toml` with `src/` layout; ruff, pyright, pytest configs.
3. `config/` templates + pydantic schemas + loader with validation errors.
4. `core/` types and interfaces exactly as in [07](07_BACKEND_ARCHITECTURE.md) §3–4.
5. `executors/mock.py`, `verifiers/` mock: deterministic, seeded, with configurable error/skill, `finish_reason=length` injection, and fingerprint switching (for future E-tests).
6. `ledger/`: SQLite + JSONL writer, reconciliation test, `report.py`.
7. `certificate/registry.py` skeleton: cells table, CRUD, states. No lifecycle logic yet.
8. `pipeline/orchestrator.py`: Baseline A (always T3 = mock-strong) through S0→S11 with stubs that log trace events.
9. `server/`: `/v1/chat/completions`, `/v1/models`, `/cascade/v1/health`, SSE trace stub.
10. `cli/`: `init`, `serve`, `ask`, `eval --suite smoke`.
11. `eval/runners/run_smoke.py`: 20 mixed mock queries, then an itemized cost/latency table.
12. Tests: unit (config, ledger, registry, mock), integration (endpoint round-trip with an OpenAI SDK client).
**Done criterion:** one command runs the smoke suite and writes a reconciled ledger; pytest is green; the endpoint works from the OpenAI SDK.

## P0 completion record (2026-10-02)
| Part | Delivered | Tests |
|---|---|---|
| 0.1 | git (private remote), `.gitignore`/`.gitattributes`, venv 3.13, `pyproject.toml`, autosync script (privacy + secret guards) | manual: privacy=private, secret patterns blocked, push OK |
| 0.2 | `config/` schemas + loader + 5 templates (mock tiers T1–T3, MOCK prices, policy with all ablation flags, verifiers + pairing) | 9 |
| 0.3 | `core/` types, interfaces, errors, ids, flags | 6 |
| 0.4 | Mock executor (skill/difficulty, truncation, version fingerprint) + mock verifier (known β, φ) | 6 |
| 0.5 | SQLite schema v1 (all tables from docs/07), ledger (SQLite + JSONL + reconcile), pricer, report | 4 |
| 0.6 | Certificate registry skeleton: lookup/upsert/list, dependency revocation, history, change events | 5 |
| 0.7 | Pipeline S0–S11 for Setup A with trace events, shared pre-prompt, truncation guard; runtime builder | 4 |
| 0.8 | FastAPI OpenAI-compatible API (+stream, models, health, trace, SSE replay, ledger summary, certificates), local token auth; CLI init/ask/eval/report/serve/doctor | 5 |
| 0.9 | Smoke suite (20 mixed queries) + report.md; `python -m eval.runners.run_smoke` | 3 |

End-of-phase check (MEASURED, mock executors and MOCK prices, so this checks plumbing, not models):
- `pytest`: 42 passed. `ruff`: clean.
- `cascade eval --suite smoke`: 20 queries, 41 ledger rows, SQLite == JSONL, $1.5821 per 1k queries (MOCK prices), 1 truncation recovered by the guard.
- A real `cascade serve` was called by the OpenAI Python SDK (normal + streaming): correct answers, `cascade` extension present, ledger counted 2 queries.
