# 06 — System Architecture

## 1. Two planes
- **Data plane:** the per-request path (S0–S11). It must be fast and deterministic given config and cell states.
- **Control plane:** everything that produces or maintains decisions offline or in the background. That includes calibration, the certificate lifecycle (N5), verifier audits, fingerprint probes, replay and recertification jobs, drift monitoring, and gated strategy-memory updates.

The data plane only **reads** cell states and calibrated parameters. The control plane **writes** them, and each write is versioned.

## 2. Executors and tiers
| Tier | Executors (examples; real names come from `models.yaml`) | Typical use |
|---|---|---|
| T0 | Rules / templates / exact cache; SymPy solver; sandboxed Python | Greetings, arithmetic, symbolic math, exact recompute |
| T1 | Local small model (Ollama/vLLM), with sub-tiers T1a/T1b… | "Normal" band |
| T2 | Mid API model(s), with sub-tiers | "Medium" band |
| T3 | Strong API model(s) | "Hard" band, plus the fail-safe destination |
| R | Retrieval (Chroma/FAISS + sentence-transformers) | Adds evidence for factual queries; combined with any tier |

Owner's mapping: normal/medium/hard = T1/T2/T3. Decimals in the score choose the sub-tier model through calibrated sub-cut points.

## 3. Request pipeline (data plane)

| Stage | Name | What it does | Output |
|---|---|---|---|
| S0 | Ingress | OpenAI-compatible API / MCP tool / UI / CLI; creates `query_id`, attaches `session_id` | `TaskRequest` |
| S1 | Pre-filter | Rules: greetings, trivial arithmetic, language detection, always-escalate categories (medical, legal, financial, security, code-exec) → severity floor | short-circuit or flags |
| S3a | Break-even gate (pre-estimator) | Near-free features (length, regex, session state). If the expected savings from orchestration are below the estimator + verifier overhead, go direct to the default path | bypass or continue |
| S2 | Estimator | Embedding + heads → score s∈[0,10], uncertainty u, task_type, verifiable flag, length class L0–L3, severity | `Estimate` |
| S3b | Break-even (post-estimator) | Decides whether verification and escalation are worth their cost for this query | verify plan |
| S4 | Session (N2) | Smoothed session score; hysteresis switch decision; handoff summary if switching; compacts history to the smallest candidate context window | session decision |
| S5 | Route + cell lookup (N3, N5) | Maps (task, s, u, session) to a cell. Margin rule: if \|s−b\| < u, go up one tier or force verification. If the cell is REVOKED, apply fail-safe reroute | `RouteDecision` |
| S6 | Execute | Calls the executor with the shared pre-prompt and style profile; the truncation guard continues on `finish_reason=length` | `ExecResult` |
| S7 | Verify (N1) | Verifier paired to (tier, task); records β-relevant info; may emit an audit sample (N5) | `VerifierResult` |
| S8 | Workspace | Stores artifacts with provenance and trust level; reuses valid artifacts on escalation | artifact ids |
| S9 | Accept / escalate | Calibrated acceptance rule per cell; escalate one tier on failure, at most 2 escalations | accept or loop to S5 |
| S10 | Concise (N4) | Delivers the shortest certified length class; completeness check on samples | final text |
| S11 | Ledger + telemetry | Writes every cost term; emits trace events for the UI; feeds the drift monitor | ledger rows |

S3a runs **before** the estimator on purpose, so it can save the estimator's cost (decision D-007).

## 4. Control plane jobs
| Job | Trigger | Writes |
|---|---|---|
| `calibrate` | manual / after label collection | `cert_cells` (new epoch), boundaries, thresholds |
| `audit_verifiers` (N1) | per phase; on verifier change | `verifier_audits`, β estimates |
| `fingerprint_probe` (N5) | scheduled (e.g. hourly) and on startup | `fingerprints`, `change_events` |
| `monitor` (N5) | continuous, on audit labels | e-process values; alarms → `change_events` |
| `revoke` (N5) | on a change event | `cert_cells.state=REVOKED` for dependents |
| `recertify` (N5) | after revoke | `replays`, carry-over labels, new audit requests, then new certificate or stays REVOKED |
| `strategy_update` (gated) | periodic | proposed policy, shadow evaluation, apply or roll back |
| `drift_watch` | continuous, label-free | drift signals; requests audits (never revokes by itself) |

## 5. Sequence: one request
```mermaid
sequenceDiagram
  participant C as Client (UI/MCP/OpenAI SDK)
  participant G as Gateway
  participant P as Pipeline
  participant R as Cell registry
  participant X as Executor
  participant V as Verifier
  participant L as Ledger
  C->>G: chat.completions(model="cascade")
  G->>P: TaskRequest
  P->>P: S1 prefilter, S3a gate, S2 estimate, S4 session
  P->>R: lookup cell(task, s, session)
  R-->>P: CERTIFIED / REVOKED(+failsafe target)
  P->>X: run(prompt + style profile)
  X-->>P: ExecResult
  P->>V: verify(result)
  V-->>P: pass/fail (+audit sample?)
  alt accepted
    P->>P: S10 concise
  else rejected
    P->>X: escalate (tier+1, reuse artifacts)
  end
  P->>L: cost rows (every term)
  P-->>G: answer + certificate summary + trace id
  G-->>C: OpenAI-format response (+ cascade extension)
```

## 6. Sequence: change event (N5)
```mermaid
sequenceDiagram
  participant F as Fingerprint probe
  participant E as Change-event bus
  participant R as Cell registry
  participant S as Fail-safe router
  participant RP as Replay/recertify
  participant A as Audit allocator
  F->>E: model T2a fingerprint changed
  E->>R: revoke cells depending on T2a
  R->>S: traffic for those cells → nearest certified cell above
  E->>RP: replay calibration prompts on new T2a
  RP->>RP: equivalent answers → carry labels over
  RP->>A: flip set + targeted audit request
  A-->>RP: new labels
  RP->>R: exact binomial / e-value test passes → reissue (new epoch)
  R->>S: restore normal routing for reissued cells
```

## 7. Deployment modes
| Mode | Where | Executors | Notes |
|---|---|---|---|
| M1 Laptop + API | Owner's laptop | T0, T2, T3 via aggregator key; T1 optional (small model on RTX 3050 4 GB, e.g. a 1–3B 4-bit) | Stage A experiments, UI demo |
| M2 Lab GPU | College lab | T1 (and possibly T2) as larger local models via vLLM (Linux) or Ollama; T3 via API | Stage B, measured energy |
| M3 Connector | Any machine | Same as M1 or M2 | Claude Code / Antigravity / other agents call through MCP or the OpenAI base_url |

All three modes run the same package. Only `models.yaml` and `settings.yaml` differ.

## 8. State stores
- SQLite `cascade.db`: ledger, workspace, certificates, sessions, audits, fingerprints. Schemas are in [07](07_BACKEND_ARCHITECTURE.md).
- JSONL logs: an append-only mirror of ledger and trace events, one file per run.
- Artifacts directory: estimator weights, calibration snapshots (hashed), and replay caches.
- Keys: OS keyring or environment variables only ([22](22_SECURITY_AND_KEYS.md)).
