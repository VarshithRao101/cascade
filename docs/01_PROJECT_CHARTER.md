# 01 — Project Charter (PID)

| Field | Value |
|---|---|
| Project | CASCADE: self-healing, risk-certified LLM orchestration |
| Owner | Project owner (the user) |
| Engineering | Claude (Claude Code), under the owner's direction |
| External roles (TBD) | Patent attorney; lab GPU admin; optional academic advisor/co-author |
| Charter date | 2026-10-02 |
| Status | Planning complete; awaiting go-ahead for P0 |

## 1. Purpose
Build and measure a system that answers queries at lower **net** cost than always using the strongest model, while **certifying** that the error rate among delivered answers stays at or below an operator-set ε. That certificate must stay valid while models, verifiers, routers, and traffic change. The primary outputs are a **patent application** and a **research paper**. The working software (package, endpoint, MCP, UI) is both the experimental apparatus and the demonstrator.

## 2. Background
- Routing, cascades, conformal routing, and verifier-gated escalation all exist already as of 2026 (see [04_PRIOR_ART.md](04_PRIOR_ART.md)). The owner's base idea (a 0–10 score mapping to tiers, decimals picking the model, concise answers) is therefore a **feature, not the novelty**.
- The novelty search on 2026-10-02 identified five points, N1–N5. N5 (Self-Healing Risk Certificates) leads. See [03_NOVELTY.md](03_NOVELTY.md).

## 3. Objectives
| ID | Objective | Measure |
|---|---|---|
| O1 Research | Show measured net-cost reduction against strong-only, with certified delivered error ≤ ε | Held-out test tables with bootstrap CIs |
| O2 Research (lead) | Show that the certificate survives change events (model swap, verifier swap, router update, drift) with no silent violation, at a recertification label cost proportional to answer flips | Change-event experiments E1–E6 ([11](11_DATA_AND_EVALUATION.md)) |
| O3 IP | Complete an invention disclosure for N5 (+N1, N2) and hand it to an attorney before any public release | Dated disclosure document |
| O4 Publication | Write a paper draft with all ablations and negative results | Draft in `paper/` (later) |
| O5 Product | Package + endpoint + MCP + UI working end-to-end on a fresh machine and on the lab GPU | Install test, client tests, demo script |
| O6 Learning | The owner understands every component well enough to defend it | Owner walkthroughs per phase |

## 4. Scope
**In scope**
- The pipeline stages S0–S11 ([06](06_SYSTEM_ARCHITECTURE.md)) and N1–N5.
- Stage A (API models), Stage B (local models on the lab GPU), Stage C (comparison).
- Datasets and baselines in [11](11_DATA_AND_EVALUATION.md).
- Local UI, OpenAI-compatible endpoint, MCP server, pip packaging.

**Out of scope (for now)**
- Multi-user hosted SaaS, billing, and accounts.
- Training or fine-tuning LLMs. Distillation loops of the RouteNLP type are prior art and not our claim.
- Data-center or API energy claims. API energy is estimated and labeled only.
- Mobile APK. A later wrapper is possible (see [09](09_UI_SPEC.md)).
- Causal DAG "blast-radius" invalidation from source doc 2. Deferred unless failure mining demands it.

## 5. Deliverables
| ID | Deliverable | Phase |
|---|---|---|
| D1 | `cascade` Python package, CLI, configs | P0 onward |
| D2 | Ledger, plus reproducible baseline tables (A, B) | P1 |
| D3 | Calibration engine + certificate cells (LTT, exact binomial) | P2 |
| D4 | Concise controller + truncation guard + N4 | P3 |
| D5 | Verifier suite + blind-spot audits + N1 acceptance | P4 |
| D6 | Session logic + N2 hysteresis + workspace + break-even | P5 |
| D7 | Certificate lifecycle N5 (fingerprints, revocation, fail-safe routing, replay, carry-over, audits, e-process) | P6 |
| D8 | MCP server + full UI + packaging polish | U-track, finished in P7 |
| D9 | Stage B lab-GPU results incl. measured energy | P8 |
| D10 | Ablations, failure-mining report, paper draft, invention disclosure | P9 |

## 6. Success criteria
All of these are TARGETS. None is a claim until measured.
- **S1** On held-out test data, every cell marked CERTIFIED has delivered error ≤ ε, at the stated δ, across repeated random splits.
- **S2** Net cost per 1k queries is below Setup A (strong-only), with accuracy within about 1 point and accepted-answer error within ε.
- **S3 (N5)** In each change-event experiment, the fraction of time windows with delivered error > ε is ≤ δ. We report recertification labels against a full recalibration.
- **S4** Each of N1–N5 has an ablation showing a measured effect, or it is cut and the cut is documented.
- **S5** A fresh `pip install` works. An OpenAI SDK client, an MCP client (Claude Code), and the UI all work against the same server.
- **S6** The invention disclosure is complete before any public artifact.

## 7. Approach
- Reuse first: about 70% of the plumbing comes from existing open-source work (ESTIMATE; [14](14_REUSE_PLAN.md)). Our own code concentrates on N1–N5, calibration, and the certificate lifecycle.
- Work in small verified steps and report numbers, not adjectives.
- The mock provider comes first, so every component is testable offline at zero cost.

## 8. Constraints
- Dev laptop: Windows 11, RTX 3050 4 GB, no Docker. Lab GPU specs are unknown.
- No API budget cap (owner decision), but the ledger, dry-runs, and approval before long jobs are mandatory.
- Repo stays private; no public disclosure before IP review.

## 9. Governance
- Decisions are logged in [15_DECISIONS.md](15_DECISIONS.md). The owner approves every phase transition.
- Open questions are tracked in [19_OPEN_QUESTIONS.md](19_OPEN_QUESTIONS.md).
- Risks are tracked in [16_RISKS_AND_ASSUMPTIONS.md](16_RISKS_AND_ASSUMPTIONS.md).
- [20_SESSION_LOG.md](20_SESSION_LOG.md) is updated at the end of every working session.
