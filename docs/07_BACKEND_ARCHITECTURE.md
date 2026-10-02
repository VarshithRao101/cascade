# 07 — Backend Architecture

## 1. Layering (clean architecture)
```
core  ←  domain services (router, calibration, certificate, session, acceptance, concise)
      ←  adapters (executors, verifiers, storage, telemetry)
      ←  interfaces (server/openai_api, server/mcp, cli, ui static)
```
- `core/` holds pure types, interfaces (Protocols/ABCs), errors, and ids. It has **no** third-party imports except pydantic.
- Domain services depend only on `core` interfaces, never on LiteLLM, SQLite, or FastAPI directly.
- Adapters implement the interfaces. Swapping Ollama for vLLM, or Chroma for FAISS, touches only adapters.
- Interfaces are thin: they parse input, call `Pipeline`, and format output.

## 2. Package layout
```
cascade/                         # repo root
  pyproject.toml  README.md  CLAUDE.md  .env.example  .gitignore
  config/
    settings.yaml   models.yaml   prices.yaml   policy.yaml   verifiers.yaml
  src/certcascade/
    core/           types.py  interfaces.py  errors.py  ids.py  flags.py
    config/         loader.py  schema.py           # pydantic-validated YAML
    pipeline/       orchestrator.py  stages.py  trace.py
    prefilter/      rules.py  severity.py  lang.py
    estimator/      features.py  model.py  train.py  heads.py
    router/         boundaries.py  lattice.py  margin.py  break_even.py  failsafe.py
    session/        state.py  hysteresis.py  handoff.py  switch_matrix.py  compaction.py
    executors/      base.py  mock.py  api_llm.py  local_llm.py  solver.py  retrieval.py  sandbox.py
    verifiers/      base.py  math_sympy.py  math_resolve.py  code_tests.py  retrieval_support.py
                    agreement.py  judge.py  audit_blindspot.py
    acceptance/     rule.py  escalation.py
    calibration/    ltt.py  bounds.py  cells.py  fit.py  pooling.py
    certificate/    registry.py  fingerprint.py  events.py  revocation.py  failsafe.py
                    replay.py  carry_over.py  equivalence.py  audit.py  monitor.py
    concise/        style.py  length_policy.py  completeness.py  truncation_guard.py
    workspace/      store.py  trust.py
    ledger/         ledger.py  costs.py  report.py
    telemetry/      energy_nvml.py  energy_estimate.py  latency.py
    drift/          signals.py  watch.py
    memory/         bandit.py  gate.py
    storage/        db.py  migrations/
    server/         app.py  openai_api.py  cascade_api.py  events_sse.py  mcp_server.py  static/
    cli/            main.py
  ui/                              # frontend source (see doc 09)
  eval/   datasets/  runners/  metrics/  reports/  change_events/
  tests/  unit/  integration/  fixtures/
  docs/
  runs/                            # gitignored outputs
```
Distribution and import name: `certcascade` (D-019). The CLI command is `cascade`.

## 3. Core types (pydantic, abridged)
```python
class TaskRequest(BaseModel):
    query_id: str; session_id: str | None; turn: int
    messages: list[Message]            # OpenAI-style
    user_overrides: Overrides          # e.g. detailed=True, epsilon=None
    source: Literal["openai_api","mcp","ui","cli","eval"]

class Estimate(BaseModel):
    score: float                       # s in [0,10]
    uncertainty: float                 # u (interval half-width)
    task_type: Literal["chat","math","code","factual","reasoning","other"]
    verifiable: bool
    length_class: Literal["L0","L1","L2","L3"]
    severity: float                    # [0,1]
    estimator_version: str

class CellKey(BaseModel):
    task_type: str; executor_id: str; verifier_id: str; band: str
    length_class: str | None = None; session_state: str | None = None

class CellState(BaseModel):
    key: CellKey; state: Literal["CERTIFIED","PROVISIONAL","REVOKED","UNCERTIFIED"]
    epsilon: float; delta: float; n: int; k: int; p_value: float
    threshold: float | None; epoch: int; deps: dict[str, str]  # component -> fingerprint
    failsafe_target: CellKey | None

class RouteDecision(BaseModel):
    cell: CellKey; cell_state: str; reason: str
    margin_bump: bool; failsafe: bool; escalation_index: int

class ExecResult(BaseModel):
    text: str; artifacts: list[str]; tokens_in: int; tokens_out: int; cached_tokens: int
    latency_ms: float; cost_usd: float; finish_reason: str; model_fingerprint: str
    provenance: dict; energy_j: float | None; energy_kind: Literal["measured","estimate","none"]

class VerifierResult(BaseModel):
    verifier_id: str; passed: bool; score: float | None; cost_usd: float
    evidence: dict; audit_sampled: bool

class CascadeResponse(BaseModel):
    text: str; certificate: CertificateSummary; trace_id: str; assurance: Literal["certified","low","abstain"]
```

## 4. Key interfaces
```python
class Executor(Protocol):
    id: str
    def run(self, task: ExecTask, workspace: Workspace, budget: Budget) -> ExecResult: ...
    def fingerprint(self) -> str: ...            # N5

class Verifier(Protocol):
    id: str
    def verify(self, task: ExecTask, result: ExecResult, workspace: Workspace) -> VerifierResult: ...

class CellRegistry(Protocol):                    # N5
    def lookup(self, key: CellKey) -> CellState: ...
    def revoke(self, deps_changed: dict[str, str], reason: str) -> list[CellKey]: ...
    def reissue(self, state: CellState) -> None: ...

class Equivalence(Protocol):                     # N5 carry-over
    def equivalent(self, task_type: str, a_old: str, a_new: str, ctx: dict) -> bool: ...
```

## 5. SQLite schema (initial)
```sql
CREATE TABLE ledger_events (
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, run_id TEXT, query_id TEXT, session_id TEXT, turn INT,
  stage TEXT, component TEXT, executor_id TEXT, model_name TEXT, model_fingerprint TEXT,
  cost_term TEXT,           -- router|estimator|verifier|generation|escalation|history|cache_loss|handoff|failsafe_overhead|audit|energy
  tokens_in INT, tokens_out INT, cached_tokens INT, cost_usd REAL, latency_ms REAL,
  energy_j REAL, energy_kind TEXT, price_version TEXT, prompt_hash TEXT, cell_id TEXT, extra JSON);

CREATE TABLE cert_cells (
  cell_id TEXT PRIMARY KEY, task_type TEXT, executor_id TEXT, verifier_id TEXT, band TEXT,
  length_class TEXT, session_state TEXT, state TEXT, epsilon REAL, delta REAL,
  n INT, k INT, p_value REAL, threshold REAL, epoch INT, deps JSON,
  failsafe_target TEXT, issued_at TEXT, revoked_at TEXT, revoke_reason TEXT, calibration_hash TEXT);

CREATE TABLE cert_evidence (cell_id TEXT, epoch INT, item_id TEXT, label INT, source TEXT,  -- source: labeled|carried|audit
  answer_hash TEXT, PRIMARY KEY (cell_id, epoch, item_id));

CREATE TABLE change_events (id INTEGER PRIMARY KEY, ts TEXT, kind TEXT,  -- model|verifier|router|config|eprocess|drift
  component TEXT, old_fp TEXT, new_fp TEXT, detail JSON, cells_revoked INT);

CREATE TABLE fingerprints (component TEXT, ts TEXT, fp TEXT, method TEXT, probe_set_hash TEXT);
CREATE TABLE replays (id INTEGER PRIMARY KEY, event_id INT, item_id TEXT, old_answer_hash TEXT,
  new_answer_hash TEXT, equivalent INT, carried_label INT);
CREATE TABLE audits (id INTEGER PRIMARY KEY, ts TEXT, cell_id TEXT, query_id TEXT, label INT,
  labeler TEXT, cost_usd REAL, reason TEXT);
CREATE TABLE verifier_audits (verifier_id TEXT, executor_id TEXT, band TEXT, task_type TEXT,
  n_wrong INT, n_wrong_passed INT, n_right INT, n_right_failed INT, beta REAL, beta_ucb REAL, phi REAL, ts TEXT);
CREATE TABLE artifacts (id TEXT PRIMARY KEY, run_id TEXT, query_id TEXT, artifact_type TEXT, content TEXT,
  producer TEXT, input_hash TEXT, trust TEXT, verified INT, created_at TEXT, ttl_s INT, parent_ids JSON);
CREATE TABLE sessions (session_id TEXT PRIMARY KEY, created_at TEXT, current_executor TEXT,
  smoothed_score REAL, switches INT);
CREATE TABLE turns (session_id TEXT, turn INT, query_id TEXT, executor_id TEXT, switched INT,
  handoff_tokens INT, PRIMARY KEY (session_id, turn));
CREATE TABLE length_audits (query_id TEXT, length_class TEXT, omission INT, correct INT, labeler TEXT);
```

## 6. Config files
- `models.yaml`: tiers, sub-tiers, providers, base_url, context window, family. **No secrets.**
```yaml
tiers:
  T1: { submodels: [ {id: t1a, provider: ollama, model: "<local-small>", ctx: 8192, family: "<fam>"} ] }
  T2: { submodels: [ {id: t2a, provider: aggregator, model: "<mid-model>", ctx: 128000, family: "<fam>"} ] }
  T3: { submodels: [ {id: t3a, provider: aggregator, model: "<strong-model>", ctx: 200000, family: "<fam>"} ] }
providers:
  aggregator: { kind: openai_compatible, base_url: "<from user>", api_key_env: CASCADE_AGGREGATOR_KEY }
  ollama:     { kind: ollama, base_url: "http://127.0.0.1:11434" }
```
- `prices.yaml`: versioned per model (input, output, and cached $/1M tokens). See [12](12_COST_ENERGY_LEDGER.md).
- `policy.yaml`: ε/δ per task type, margin rule, max escalations, `certificate.*`, `session.*`, `concise.*`, `break_even.*`, and every ablation flag.
- `verifiers.yaml`: verifier definitions and tier pairings.
- `settings.yaml`: server host/port, DB path, log dir, UI on/off, MCP on/off.

## 7. Error handling
| Situation | Behavior |
|---|---|
| Provider timeout / 5xx / 429 | Retry with backoff (bounded). Then treat as an executor failure and escalate. If the substitute cell isn't CERTIFIED, deliver LOW-ASSURANCE. Never silently fall back to an unlisted model |
| `finish_reason=length` | Truncation guard: continue (max N rounds), stitch, re-verify |
| Verifier crash | Count as "fail" (conservative) and log it |
| Unknown model price | Refuse to run until `prices.yaml` has it (no invented prices) |
| Fingerprint mismatch at startup | Revoke dependent cells before serving |
| Cell UNCERTIFIED (cold start) | Route to T3 by default; mark the answer as LOW-ASSURANCE in the trace |

## 8. Concurrency and performance
- FastAPI + asyncio; httpx for outbound calls; per-provider semaphores.
- Estimator target: < 15 ms on CPU (TARGET, to be measured). Embedding model loaded once.
- SQLite in WAL mode; ledger writes batched per request.

## 9. Feature flags (ablations)
Every flag lives in `policy.yaml` and is snapshotted into each run's metadata. Flags: `n1.*`, `n2.*`, `n3.*`, `n4.*`, `n5.*`, `be.enabled`, `ws.reuse`, `router.subtiers`, `prefilter.enabled`. See [05](05_NOVELTY_SYSTEM_MAP.md).
