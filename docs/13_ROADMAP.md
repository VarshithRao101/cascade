# 13 — Roadmap

**Current position (2026-11-03): P0-P7 COMPLETE; real-label results final on two providers (D-096, D-116), frozen tests done (D-114, D-116), real model swap recertified (D-115); hard-suite labels done on provider B (D-124); N2 switch matrix measured (D-126). Open: hard_B judge + evaluation, N4 length labels (60%), hard_A labels; all cloud jobs paused by the owner (D-127). P8 (Stage B: lab GPU, local models, energy) waits for the lab GPU details (Q10).**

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

## P1 completion record (2026-10-02)
| Part | Delivered | Tests |
|---|---|---|
| 1.0 | Node.js 24.19 LTS installed (owner approved) | — |
| 1.1 | `LiteLLMExecutor` (OpenAI-compatible + Ollama): usage/cached tokens, metadata fingerprint, key from env var only, key redacted from errors; shared truncation guard with real continuation messages | 5 (fake OpenAI server) |
| 1.2 | Dry-run estimator + approval codes: paid plans run only with the exact code for that plan | 3 |
| 1.3 | 5 datasets pulled and normalized, stratified splits frozen in `data/SPLITS.lock` (3,761 items) | 6 |
| 1.4 | Graders (numeric, Math-Verify, MC, code via isolated runner); gold check on ALL items: GSM8K 100%, MATH-500 100%, MMLU-Pro 100%, HumanEval+ 163/164, MBPP+ 376/378 → 3 broken items in `data/EXCLUSIONS.json` | 23 |
| 1.5 | Label collection (all executors × non-test items): resumable, test split refused, ledger rows, approval check | 3 |
| 1.6 | Baselines A / A0 / B (RouteLLM BERT router) from labels with bootstrap CIs; τ tuned on calibration, reported on validation | 4 |
| 1.7 | UI U0: gold/black theme, chat, Route Rail from trace events, score dial (placeholder until P2), certificate badge, tier chip, cost breakdown; served at `/` by `cascade serve` | browser-verified |

End-of-phase check (MEASURED; mock executors and MOCK prices, so plumbing only):
- `pytest`: 86 passed (including slow gold checks). `ruff` clean. UI `tsc` clean.
- `cascade labels --limit 20` on the real datasets: 1,179 jobs, 0 errors, 44 s; mock tiers ordered small < mid < strong. Dry-run estimate $2.46 vs actual $0.83 (the estimator is conservative).
- `cascade baselines`: A 91.7% [86.5, 95.8], A0 55.2%, B 90.6% at 95% strong share (B is meaningless on mocks: mock difficulty is uncorrelated with RouteLLM's score).
- RouteLLM BERT router overhead on this laptop CPU (MEASURED, 3,761 items): p50 89 ms, p95 236 ms.
- Browser: the UI chat round-trip works; no horizontal scroll at 375 px.
- Bugs found and fixed by the end check: a React effect returned a Promise (blank page); the Windows cp1252 console crashed on '↳' (regression test added).

**Blocked for the real run:**
- the aggregator base URL, model list, prices, and key (Q4, Q5);
- optionally Ollama for a local T1 (Q6).

## P2 completion record (2026-10-02)
| Part | Delivered | Tests |
|---|---|---|
| 2.1 | SYNTHETIC latent difficulty for mock executors (`evalkit/mock_difficulty.py`); full mock label matrix (9,015 labels) | — |
| 2.2 | Calibration engine: exact binomial p-values, Clopper–Pearson UCB/LCB, fixed-sequence LTT, Bonferroni split | 8 (validity under worst-case null; power; FWER) |
| 2.3 | Estimator: BGE-small embeddings + handcrafted features → bootstrap ridge ensemble (score, u), logistic task classifier, verifiable flag, length class heuristic, severity rule; save/load | 5 |
| 2.4 | `router/policy.py`: calibrated cut points over cheap→strong executors (tiers + sub-tiers), margin rule, bands | 2 |
| 2.5 | `calibration/fit.py`: per-family LTT (order from train, test on calibration), G-rel/G-abs losses, pooling for small types, fallback to strongest; `calibration/cells.py`; `cascade calibrate` | 6 (incl. end-to-end validity over 40 calibrations on 20k fresh points) |
| 2.6 | Pipeline Setup D-lite: estimator → policy → cell → fail-safe on REVOKED; server warm-up; UI dial shows the real score/u/task, fail-safe banner | 2 (routing + fail-safe on fingerprint revocation) |
| 2.7 | `cascade evaluate-d`: replay vs A/A0 + 20 re-splits with raw and significant violation counts | — |

End-of-phase check (MEASURED on MOCK labels; plumbing and statistics only, not research results):
- `pytest`: 107 passed. `ruff` clean. UI `tsc` clean.
- Estimator: validation Spearman 0.55 vs synthetic latent difficulty, 0.13 vs the ordinal target (single noisy draws); task accuracy 99.5%; warm single-query latency 19.3 ms on CPU (18.5 ms embedding).
- Calibration (ε=0.05, δ=0.1, G-rel): all 3 families certified (code n=135 k=2; factual n=350 k=5; math n=456 k=14).
- Validation replay: A $1.98/1k, 92.2%; D-lite $1.70/1k (−14%), 90.1%, excess 3.2% ≤ 5%.
- Validity, 20 re-splits: margin ON → 0 significant violations (1 raw exceedance); margin OFF → 1 significant (5%), 5 raw (25%), and only −9% cost. Margin rule kept ON (D-030).
- Live server: warm-up 12.7 s at start; requests 590 ms first / 29 ms next; answers carry "Certified · ε 0.05".

Findings to carry forward:
- The uncertainty u is wide (±1.6 on average, up to ±3.4), so the margin rule sends most traffic to the strong tier. Better u (conformal or quantile regression) is the main lever for savings. **Measure it on real labels first.**
- The first-request cold start (Hub check + model load) was about 2 minutes before the fix. Now: local-cache load + warm-up at startup.

## P3 completion record (2026-10-02)
| Part | Delivered | Tests |
|---|---|---|
| 3.1 | Length classes L0–L3: instructions, per-class max_tokens caps, `detailed` forces L3; length-aware prompt templates with separate hashes | 3 |
| 3.2 | Truncation guard: overlap-aware stitching (drops a repeated tail of ≥12 chars); per-round cap kept; an exhausted guard downgrades assurance to "low" | 3 |
| 3.3 | Completeness checker: graded correctness for verifiable items; key-fact coverage (question-aware lexical matcher, pluggable `FactMatcher`) for open-ended | 5 |
| 3.4 | N4: length-aware mock + synthetic needed length; length labels (31,560); length head (per-class correctness models, tolerance 0.03); certified per-family offsets via fixed-sequence LTT; `cascade labels-length`, `cascade calibrate` fits routing + length | 6 + 1 |
| 3.5 | Pipeline: certified class decided before generation (prompt + cap), trace `concise.final` with reason; UI length chip | 1 |
| 3.6 | `cascade evaluate-length`: tokens and accuracy per delivered class vs always-L3 and the default prompt + 20 re-splits | — |

End-of-phase check (MEASURED on MOCK labels; plumbing and statistics only):
- `pytest`: 125 passed. `ruff` clean. UI `tsc` clean.
- Length labels: accuracy L0 44.0% / L1 65.6% / L2 73.7% / L3 74.9%; mean output tokens 10 / 36 / 72 / 158.
- First length head ("shortest class that happened to be right") was biased short, so calibration had to add slack (offsets +2/+2/+3). Per-class probability head → offsets 0/0/0.
- N4 on validation: 104.6 output tokens vs 199.2 for always-L3 (**−47%**); accuracy 89.3% vs 90.1%; excess omission 0.8% ≤ ε_len 5%; per delivered class L0 n=3 100%, L1 n=62 87.1%, L2 n=234 88.9%, L3 n=74 91.9%; validity 0 raw / 0 significant violations in 20 re-splits.
- **Negative (mock artifact):** N4 uses 16% MORE tokens than the default prompt. The mock gives the default prompt L2-length tokens with no omission risk, which is unrealistic; this must be re-measured on real models.
- Live UI: answers carry a certified length chip (e.g. L2 at 90 tokens, L3 at 198).

Combined guarantee as implemented: excess error vs strong-L3 ≤ ε + ε_len with probability ≥ 1 − (δ + δ_len) (union bound).

## P4 completion record (2026-10-02)
| Part | Delivered | Tests |
|---|---|---|
| 4.1 | Real verifiers: visible-tests code verifier (doctests, arrow examples, asserts; isolated runner), SymPy arithmetic verifier, agreement verifier (second solve, answer comparison), LLM judge; `applicable` flag; mock verifier with tier-conditional, difficulty-correlated β; config validation | 19 |
| 4.2 | Verifier labels on the label matrix (`cascade verify-labels`; judge calls paid -> dry run + approval code; agreement offline from the matrix); blind-spot audits β/φ with Clopper–Pearson per (family, executor, verifier, band) on the audit split -> `verifier_audits`; `cascade audit-verifiers` | 2 + 1 |
| 4.3 | N1: pairing rule (D-043), verify-and-escalate candidates in the same fixed sequence, end-to-end certificate (D-042), cells carry the paired verifier + its fingerprint; risk-ordered LTT (D-041); 25x faster calibration (outcomes precomputed per entry executor) | 5 |
| 4.4 | Pipeline S7: verify -> pass/accept or escalate (max 2, last jump to strongest); ledger rows `verifier` (S7) and `escalation`; trace `verify.result` / `escalate`; flag `n1.verify`; UI Verification panel; HTML shell served no-cache | 3 |
| 4.5 | `cascade evaluate-n1` (A, D-lite, naive, global-beta, N1 + silent failures + re-split validity + β table); `cascade simulate-n1` (controlled correlation sweep) | 2 |

End-of-phase check (MEASURED on MOCK labels and a SYNTHETIC simulation; statistics and plumbing only, not research results):
- `pytest`: 170 passed. `ruff` clean. UI build clean. Live server (mock world, setup D): verify PASS -> accepted at mock-mid; FAIL -> escalated to mock-strong; cost terms router/estimator/generation/verifier/escalation.
- Mock verifier labels: 24,040; audits: 64 cells. β rises with generator tier as designed (e.g. math/mock-check: small 0.07, mid 0.44, strong 0.40).
- X-N1 on mock validation (ε=0.05): naive excess 7.0% (silent failures 8.0%; **40/40 re-splits significantly violate**); global-beta 2.9%, 0/40 significant, cost 0.33 of strong-only; **N1 2.1%, 0/40 significant, cost 0.58**; D-lite 3.2%, cost 0.90.
- **Negative (mock):** in the mock world the composed global-beta selection also held and was cheaper than N1. N1's advantage there is validity by construction, not cost.
- Controlled simulation (`simulate-n1`, 20 seeds, true risk on 20k test items): violations at ρ = 0 / 0.5 / 1.0 (miss-error correlation): global-beta 0% / 5% / **75%**; **N1 0% / 0% / 0%**; cost vs strong-only: global-beta 0.28, N1 0.35. This is the docs/08 checklist item: composition breaks under correlation, the end-to-end certificate does not.

Carry forward:
- Real verifier labels need real labels first (approval codes above). Judge labels are paid (dry run prints its own code).
- Kill criterion (docs/03): decide on real data whether β varies by tier and whether global-beta matches N1.

## P5 completion record (2026-10-02)
| Part | Delivered | Tests |
|---|---|---|
| 5.1 | S1 pre-filter (D-046): exact arithmetic + greetings via the T0 rules executor; severity floor and non-Latin text -> strongest; trace + ledger row | 20 + 1 |
| 5.2 | Sessions (N2 online): `session_step` (entry boundaries, smoothing α, hysteresis γ_up/γ_down, pinned, fallback), sessions/turns tables, extractive handoff summary sized to the smallest context window, `cache_loss` + `handoff` ledger rows, UI sends one session id per conversation | 4 + 2 |
| 5.3 | N2 calibration (D-047/D-048): Hoeffding–Bentkus + WSR betting p-values for bounded losses, synthetic sessions with correlated difficulty, session replay with drift + cache pricing, fixed-sequence over the γ grid, `cascade evaluate-n2` | 5 |
| 5.4 | Break-even gates (D-049): S3a ridge on cheap features, S3b expected path cost; only ever route to the strongest; `cascade evaluate-gates` | 2 + 1 |
| 5.5 | S8 workspace (D-050): artifacts with trust + provenance, exact-request reuse invalidated by policy/fingerprint change, TTL, privacy switch | 2 |
| 5.6 | End-of-phase fixes: replays and N4 use the delivered executor (D-051); switch costs follow the answering model online | — |

End-of-phase check (MEASURED on MOCK labels and SYNTHETIC sessions/drift; not research results):
- `pytest`: 209 passed. `ruff` clean. UI build clean. Live server: arithmetic -> rules (T0, router cost only); medical wording -> strongest; 3-turn session with S4 events, cache-loss + handoff rows on a switch; repeated request served from the workspace.
- Current policy (N1 + N4) on mock validation: $1.02/1k vs strong-only $1.98 (**-49%**), accuracy 94.6% vs 92.2%, excess 2.1% (eps 5%); re-splits 0 significant violations. N4: -48% output tokens vs always-L3, excess omission 1.6%.
- X-N2 (synthetic drift 0.10 down / 0.03 up, 75 validation sessions): threshold-only per-turn routing has mean session loss 6.5% and exceeds eps in **20/20** re-splits; pinned 2.6% (0/20, cost 0.65 of strong); N2 **not certified** with 196 calibration sessions (best candidate 3.9% loss, p = 0.37) -> fallback strongest after turn 1: 0.6% loss, cost 0.96.
- **Negative (mock):** N2 shows no gain over pinned sessions here (the N2 kill criterion case); the session certificate is label-hungry (~2-3x more sessions needed). Needs real multi-turn data and a measured switch matrix.
- Break-even gates: fired on 0% of mock validation queries (cheap paths are far below the strong price); neutral here, expected to matter with the paid judge verifier on real prices.
- Pre-filter on the benchmarks: 25/3,761 items (0.7%) hit the severity floor; no false arithmetic/greeting triggers.

Carry forward:
- Real multi-turn data (CoQA, Multi-IF) + switch-matrix measurement for drift (Q22).
- One shared artifacts dir (`runs/artifacts`) serves both the real and the mock config; give the mock world its own before real calibration (Q23).

## P6 completion record (2026-10-03)
| Part | Delivered | Tests |
|---|---|---|
| 6.1 | Behavioral fingerprints: 16 canaries, normalized final answers, `probe:` vs `meta:` fingerprints, history table (D-052) | 9 |
| 6.2 | Change bus: component fingerprints (executors, verifiers, estimator, policy, template), localized like-with-like revocation over full N1 paths, superseded-cell retirement, dynamic fail-safe map F(c), `failsafe_overhead` term, `cascade check-changes [--probe]` (D-053/D-054) | 6 + 1 |
| 6.3 | Recertification: replay + sound equivalence + carry-over, flip-set relabeling, verifier re-runs, agreement refresh, same fixed sequence, new epoch; `cascade recertify` (D-055) | 10 |
| 6.4 | Monitoring: e-process per cell epoch, targeted/uniform audits, drift-boosted audit rate, live audits in the pipeline (ground truth or strong reference), alarm -> revoke -> fail-safe (D-056) | 6 + 1 |
| 6.5 | Gated self-improvement: per-family exact test on held-out data, merge/rollback, change event `router_update`; `cascade propose-update` (D-057) | 2 |
| 6.6 | Stream experiments E1, E2, E3, E4, E6, E6m: static vs N5 vs N5-full vs N5-eproc; `cascade n5-stream` | 1 |

End-of-phase check (MEASURED on the MOCK world with SYNTHETIC change events; mechanism evidence, not research results):
- `pytest`: 240 passed. `ruff` clean. Live server: 9 certified cells carrying full path deps (probe + meta fingerprints, verifier, template, policy, estimator).
- E1 (announced mid-tier update) via `check-changes` + `recertify` on a world copy: metadata change detected, 6 dependent cells revoked; replay of 941 calibration items: 907 carried, **34 relabeled (96% label savings)**; all 3 families recertified (new epoch).
- Stream (5,000 queries, change at 1,000, windows of 200, eps 5%; noise floor 0/5 windows before every change):

| Event | static: windows > eps | N5: windows > eps | N5 cost vs static | labels N5 / full | detection |
|---|---|---|---|---|---|
| E1 big update | 3/20 | **0/20** | 1.30 | 325 / 941 (-65%) | immediate (announced) |
| E2 small update | 0/20 | 0/20 | 1.07 | **24 / 941 (-97%)** | immediate |
| E3 verifier swap | **12/20** | **1/20** | 1.14 | 297 / 941 | immediate |
| E4 traffic drift | 2/20 | 2/20 | 1.00 | 0 | none (excess stayed 3.7% < eps) |
| E6 silent small-tier swap | 0/20 | 0/20 | 1.03 | 426 / 941 | probe, 83 steps |
| E6m silent mid-tier swap | **16/20** | **0/20** | 1.16 | 573 / 941 | probe, 83 steps |

- **Negative / limits:** the e-process alone (no fingerprints) did not alarm on E6m within 4,000 steps at 5% audits and needed 1,061 steps at 20% audits (5/20 windows violated): behavioral probes are the main defense against silent swaps; the e-process is a slow backstop (expected O(1/(ρΔ²)) delay). Carry-over savings shrink with change size (97% small, 65% large). The gate (E5) rejected both aggressive proposals and even the unchanged policy for code/factual on validation alone: valid but underpowered with small held-out sets. E4 drift never crossed eps here, so drift detection is not yet demonstrated.

Carry forward:
- Real-provider replay and probes need dry-run estimates + approval (probes: 16 calls per executor).
- `n5.fingerprint=false` exists only in the stream harness (N5-eproc); wire it into `check-changes` for the real-data ablation.
- Theorem A write-up (P9), including the undetected-window term measured here (probe interval / e-process delay).

## P7 completion record (2026-10-03)
| Part | Delivered | Tests |
|---|---|---|
| 7.1 | MCP server (D-058): 5 tools + 3 resources, `cascade mcp`, side-effect-free `Pipeline.preview()`, background warm-up with a load lock | 2 (in-process + real stdio subprocess) |
| 7.2 | UI backend: `/cascade/v1/events`, `/ledger/overview` (serving vs offline costs), `GET/PUT /config/models` (whole-config validation, D-062), write-only `POST /keys` (keyring/.env, D-059), `/settings` (MCP snippets) | 6 |
| 7.3 | UI screens (D-063): Certificates, Ledger, Models & Tiers (+ masked key entry), Settings; navigation; onboarding banner when a configured provider has no key; checked at desktop and 375 px (no page-level horizontal scroll) | build + tsc |
| 7.4 | Packaging (D-060): extras, version 0.1.0, wheel with UI/templates/SQL; fresh venv `[server,mcp]` -> init, doctor, smoke (95% mock accuracy, ledger reconciled), ask, MCP demo all pass | manual (scripted) |
| 7.5 | `cascade doctor`: extras, key source (never the value), provider reachability via /models (free), DB quick_check, certificate counts, fingerprint age, calibration/world mismatch (D-061), GPU | manual |
| 7.6 | `eval/runners/mcp_demo.py` (U3 scripted demo) on the fresh install and on the calibrated mock world | manual |

End-of-phase check:
- `pytest`: 248 passed. `ruff` clean. UI `tsc` + build clean.
- Real config doctor: motapis key set (env), provider reachable (17 models), no calibration yet (correct after D-061).
- MCP demo on the calibrated mock world: arithmetic and greetings -> T0 rules (low assurance); a factual question -> T1 certified; a proof -> T2 certified; medical dosage -> T3 (severity floor); connect time 2.7 s.
- Not done (needs the owner): registering with the real Claude Code (`claude mcp add cascade -- cascade mcp --config-dir <path>` changes the owner's Claude config) and verifying Antigravity's config format (Q28). Tauri wrapper not started (optional, Q12).
