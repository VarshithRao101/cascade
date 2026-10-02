# 12 — Net-Cost Model, Ledger, and Energy

## 1. Net cost (per query)
```
net_cost = router + estimator + verifier + Σ_attempts generation
         + escalation_overhead + history_resend + cache_loss + handoff_summary
         + failsafe_overhead (N5) + audit (N5, amortized) + recert (N5, amortized)
         + energy_cost (local, measured) + gpu_amortization (local, ASSUMPTION)
```
Each term is a separate `cost_term` value in `ledger_events` and is reported separately. No term may be omitted from a reported total.

| Term | Definition | Source |
|---|---|---|
| router | Pre-filter + break-even gate compute (CPU time × assumed $/CPU-s; usually ≈0, but still logged) | measured time |
| estimator | Embedding + heads compute | measured time |
| verifier | Tokens or compute of every verification call | ledger |
| generation | Tokens of every executor attempt | provider usage |
| escalation_overhead | Generation spent on attempts that were rejected | derived |
| history_resend | Input tokens re-sent as conversation history | derived |
| cache_loss | (uncached − cached price) × tokens lost to a model switch | derived via prices |
| handoff_summary | Tokens to create a handoff summary (N2) | ledger |
| failsafe_overhead | Cost of the fail-safe tier minus the cost of the revoked cell's normal path | derived |
| audit / recert | Labeling + replay costs, amortized per query over the epoch | ledger |
| energy_cost | Measured net joules × $/kWh (ASSUMPTION, configurable) | NVML |
| gpu_amortization | Hardware $/hour × busy time (ASSUMPTION) | config |

## 2. prices.yaml (versioned)
```yaml
version: "2026-10-02a"
currency: USD
models:
  t2a: { input_per_mtok: 0.00, output_per_mtok: 0.00, cached_input_per_mtok: 0.00, source: "<aggregator price page>", checked: "2026-10-02" }
  t3a: { input_per_mtok: 0.00, output_per_mtok: 0.00, cached_input_per_mtok: 0.00, source: "...", checked: "..." }
local:
  electricity_per_kwh: 0.00      # ASSUMPTION, set by owner
  gpu_hourly_amortized: 0.00     # ASSUMPTION
cpu_per_second: 0.0              # ASSUMPTION (≈0 for local CPU)
```
The real numbers are filled in when the owner provides the aggregator details. **Unknown model → refuse to run.** Every ledger row stores `price_version`.

## 3. Ledger
- Writes go to SQLite `ledger_events` ([07](07_BACKEND_ARCHITECTURE.md) §5) **and** to append-only JSONL `runs/<run_id>/ledger.jsonl`. They must reconcile; a test checks the totals.
- One row per (query, stage, component, cost_term).
- `cascade report <run_id>` produces:
  - cost per 1k queries by term (table + stacked bar);
  - tokens in/out by executor;
  - latency p50/p95 by stage;
  - escalation and fail-safe rates;
  - router overhead % = (router + estimator + verifier) / net_cost.

## 4. Break-even gate formulas
- **S3a (pre-estimator):** bypass orchestration when Ê[savings | cheap features] ≤ C_est + C_verify_expected + λ_L · T_overhead. Ê[savings] comes from a tiny model on cheap features (length, regex class, session state), trained on ledger history.
- **S3b (post-estimator):** skip verification when the expected cost of an error times its severity is less than the verifier cost **and** the cell's certificate allows unverified acceptance. This is never allowed for severity-floored categories.
- Both gates are ablated (`be.enabled`), and their misjudgments are counted in failure mining.

## 5. Energy (Stage B, local)
- NVML board power sampled at about 20 Hz (TARGET rate; record the real rate) in a background thread.
- Idle baseline: 60 s with models resident in VRAM, before each run block. Record the mean and std.
- E_gross = ∫ P(t) dt over the request interval. E_net = E_gross − P_idle · Δt.
- With batching or concurrency, attribute energy by token share within overlapping intervals. Record batch size and concurrency.
- Reported: J/query, J/correct answer, and Wh per 1k queries. A wall meter is used as a cross-check if available.
- **API energy:** shown only as `ESTIMATE (ASSUMED)` using a configurable Wh/1k-tokens constant. It is never mixed into measured totals and never claimed as a saving.
- CodeCarbon is optional for CPU/RAM estimates, labeled as estimates.
