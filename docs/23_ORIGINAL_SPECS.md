# 23 — Original Source Specs (summary and reconciliation)

The owner supplied two documents on 2026-10-02. This file keeps their substance so future sessions don't need the original paste. Decision D-001: **Doc 1 is the source of truth; Doc 2 is background.**

## Doc 1 — "CASCADE: Verified, Risk-Controlled Adaptive Model Orchestration" (engineering spec)
- **Thesis:** cut net cost versus strongest-only while keeping error among delivered answers ≤ an operator-set ε. Count router, verifier, retries, escalations, history re-sending, and electricity. The contribution is the measured system and its calibrated boundaries, not the idea of routing.
- **Prior art acknowledged:** RouteLLM, the GPT-5 router, cascades/speculative cascades, conformal/selective risk control (COIN, LEC, selective code generation, CovCal), verifier blind spots, model-switch drift / MTRouter, DAG lineage (REVISE, Musubito), brevity (Chain of Draft, TALE), GreenServ.
- **Flow (S0–S11):**
  - interface with a "Cascade" model option + OpenAI-compatible `model="cascade"`;
  - rules pre-filter with always-escalate categories;
  - estimator (s∈[0,10], u, task_type, verifiable flag, L0–L3, severity);
  - break-even check;
  - session logic (smoothing, sticky model, handoff summary, cost charged);
  - calibrated boundaries per task type with margin rule |s−b|<u and pooling for rare types;
  - execute with shared pre-prompt/style profile and compacted history sized to the smallest context window;
  - verify (SymPy/second solve, sandbox tests, retrieval support, conservative policy for unverifiable) with audited blind-spot rates;
  - workspace with provenance and trust levels;
  - accept/escalate (max 2);
  - concise controller + truncation guard;
  - ledger, drift monitor (RECALIBRATE), strategy memory (bandit) only inside the safe region.
- **Hypotheses H1–H7:** net-cost accounting/break-even; blind-spot-aware guarantee; handoff drift; unverifiable queries; trust-aware reuse; pooled calibration; brevity safety. Each must be ablated.
- **Cost model:** itemized net cost; versioned prices.yaml; API energy as an ESTIMATE only, local energy MEASURED.
- **Length policy:** L0 minimal / L1 short / L2 compact structured / L3 detailed. Shared pre-prompt: "Answer in the shortest natural, human-sounding form that is fully correct and complete. No preamble, no repetition, no restating the question. Use more length only when the problem requires it, and then stay compact." The user can override with "detailed". Compress only the final answer. Handle `finish_reason=length` by continuing. Run a completeness check and report accuracy per length class.
- **Stages:** A (API, mock first, dry-run), B (lab GPU, recalibrate, NVML energy, idle subtraction), C (compare/decide). Setups A/B/C/D plus ablations; train/val/test plus a shifted split; freeze test.
- **Metrics:** accuracy per task/length class, accepted error vs ε, net cost per 1k (itemized), tokens, latency p50/p95, escalation/misroute, silent failure, blind spot, router overhead, reuse, handoff drift, energy, bootstrap CIs.
- **Failure mining** after every run. Tech stack: Python 3.11+, FastAPI, pydantic, SQLite, pytest, LiteLLM, Ollama/vLLM, SymPy, FAISS/Chroma, sentence-transformers, scikit-learn, CodeCarbon + pynvml, pandas, matplotlib, YAML.
- **Phases:** P0–P8, with honesty rules.

## Doc 2 — "Master Technical Blueprint & Research Specification"
Useful parts we kept:
- the T0–T3 tier naming plus symbolic and retrieval engines;
- the unified module interface;
- the workspace `artifacts` schema;
- truncation-guard wording;
- NVML energy method with idle subtraction;
- the competitive baseline list (all-strong, all-cheap, RouteLLM, FrugalGPT, fixed tool pipeline, tool router);
- failure types (silent under-computation, over-computation, orchestration drag);
- patent-before-paper sequencing (now in [17](17_IP_AND_PUBLICATION.md), subject to the attorney).

Problems found (why it is background only):
- Unmeasured claims: "strictly superior Pareto frontier", "50–75% power reduction", "70–80% of queries", "$10M crisis", "first unified…".
- Several citations could not be verified at the time. Some were later confirmed to exist (e.g. RouteNLP, "Cheap Verifiers, Large Blind Spots", the ACL 2026 SRW conformal routing paper); every citation must be checked before use ([04](04_PRIOR_ART.md)).
- Risk math: one Hoeffding bound combined with an argmin over many thresholds is invalid. Replaced by LTT + exact binomial (D-006).
- Blind-spot definition: q_v was defined as P(wrong | pass) but used as P(pass | wrong). Fixed to β = P(pass | wrong) (docs/08 §5).
- Outdated model names (GPT-4o, Claude 3.5): irrelevant, since models are config-driven.
- The "minus NVML energy objective" ablation is meaningless in Stage A; moved to Stage B.
- Causal DAG blast-radius invalidation is beyond scope for now (D-018).
