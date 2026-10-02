# 02 — Thesis and Claim Ledger

## Thesis (the claim we test, in one paragraph)
A heterogeneous LLM cascade can deliver answers at lower **net** cost than always using the strongest model, while certifying that the error rate among delivered answers stays at or below an operator-set ε with probability at least 1−δ. With **self-healing certificates**, that guarantee keeps holding as models, verifiers, routing policies, and traffic change. When the system is uncertain it spends more money, and it never silently loses quality. "Net" includes the router, estimator, verifiers, retries, escalations, history re-sending, cache loss, and (for local runs) electricity.

## The paper story (one sentence per role)
- **Lead (N5):** Risk certificates for routed LLM systems are snapshots that silently expire. We make them revocable per cell, fail-safe, and cheap to repair.
- **Enabler (N1):** The certificate must account for verifier misses, and those depend on which tier generated the answer.
- **Enabler (N2):** In conversations, the certificate must survive model switches, which hysteresis boundaries make calibratable.
- **Support (N3):** A single calibration covers solvers, retrieval, and models.
- **Support (N4):** Shorter answers are chosen only when the omission risk is certified.

## Claim ledger
Status values: HYPOTHESIS, IN-TEST, SUPPORTED (measured, with link), REFUTED (measured, with link), CUT.

| ID | Claim | Status | Evidence |
|---|---|---|---|
| C1 | Setup D has lower net cost per 1k queries than Setup A, at accuracy within about 1 point | HYPOTHESIS | — |
| C2 | Every CERTIFIED cell has held-out delivered error ≤ ε (at δ) | HYPOTHESIS | — |
| C3 (N1) | A cascade gated by a naive verifier exceeds ε under realistic blind spots; the N1 certificate does not | HYPOTHESIS | — |
| C4 (N1) | Verifier blind-spot rate β varies significantly by generator tier (replicating "Cheap Verifiers" in our setting) | HYPOTHESIS | — |
| C5 (N2) | Hysteresis switching reduces handoff-induced violations and switch count against threshold-only and pinned-session baselines, at equal or lower cost | HYPOTHESIS | — |
| C6 (N3) | Joint lattice calibration certifies more traffic at cheaper executors than per-stage calibration | HYPOTHESIS | — |
| C7 (N4) | Risk-controlled length selection cuts output tokens while omission risk stays ≤ ε_len | HYPOTHESIS | — |
| C8 (N5) | Under change events E1–E6, static certificates violate ε silently; self-healing certificates do not (violation rate ≤ δ) | HYPOTHESIS | — |
| C9 (N5) | Recertification labels scale with the number of answer flips, not the size of the calibration pool | HYPOTHESIS | — |
| C10 | The break-even gate (S3a) reduces net cost on short/trivial traffic compared with always routing | HYPOTHESIS | — |
| C11 | Measured local energy per correct answer (Stage B) is lower for D than for A on the same hardware | HYPOTHESIS | — |

## What we explicitly do NOT claim
- That routing, cascades, conformal routing, verifier-gated escalation, multi-turn routing, or length-aware routing are new. They are prior art ([04](04_PRIOR_ART.md)).
- That a 0–10 difficulty score, or decimals selecting a model inside a tier, is novel. It is a feature.
- Any energy saving for API calls. These are estimates only, always labeled.
- Any percentage saving before it is measured on our held-out test set.
- That guarantees hold without their assumptions. Every guarantee states its assumptions ([16](16_RISKS_AND_ASSUMPTIONS.md)).

## Wording rules (docs, UI, paper, patent drafts)
- Banned until measured: "90% cheaper", "zero hallucinations", "guaranteed correct", "first ever", "state of the art".
- "Guarantee" always carries its conditions, e.g. "delivered error ≤ ε with probability ≥ 1−δ, assuming exchangeability within an epoch".
- Every number carries one of these tags: MEASURED (with run id), ESTIMATE, TARGET, or ASSUMPTION.
- Negative results are reported in the same table format as positive ones.
