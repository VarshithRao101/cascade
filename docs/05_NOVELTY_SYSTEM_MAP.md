# 05 — Novelty → System Map

Shows where each novelty point lives: pipeline stage ([06](06_SYSTEM_ARCHITECTURE.md)), module ([07](07_BACKEND_ARCHITECTURE.md)), storage, config, phase ([13](13_ROADMAP.md)), experiment ([11](11_DATA_AND_EVALUATION.md)), and ablation flag.

## Where the novelty hooks into the flow

```mermaid
flowchart LR
  Q[Query] --> S1[S1 Pre-filter]
  S1 --> S3a[S3a Break-even gate]
  S3a --> S2[S2 Estimator<br/>s, u, task, L, severity]
  S2 --> S4[S4 Session<br/>N2 hysteresis]
  S4 --> S5[S5 Boundaries + cell lookup<br/>N3 lattice · N5 cell state]
  S5 --> S6[S6 Execute]
  S6 --> S7[S7 Verify<br/>N1 tier-conditional β]
  S7 --> S9{S9 Accept?<br/>N1 rule}
  S9 -- no --> S5
  S9 -- yes --> S10[S10 Concise<br/>N4 risk-length]
  S10 --> OUT[Answer + certificate]
  subgraph CP[Control plane]
    CAL[Calibration engine<br/>LTT exact binomial]
    CERT[N5 Certificate lifecycle<br/>fingerprint · revoke · failsafe · replay · carry-over · audit · e-process]
  end
  CAL -.cells.-> S5
  CERT -.states.-> S5
  S7 -.audit samples.-> CERT
```

## Master mapping table

| Novelty | Pipeline stage(s) | Modules | Storage tables | Config keys | Phase | Experiments | Ablation flag(s) | Key metrics |
|---|---|---|---|---|---|---|---|---|
| **N5** Self-healing certificates | S5 (cell state lookup, fail-safe reroute), S11 (audits + e-process) | `certificate/registry` (revoke, F(c), reissue), `certificate/fingerprint` (canaries), `certificate/changes` (change bus), `certificate/recert` (replay + carry-over), `certificate/monitor` (audits, e-process), `certificate/gate` (gated updates), `evalkit/n5_stream` | `cert_cells`, `cert_history`, `change_events`, `fingerprints`, `replays`, `audits`, `monitors` | `policy.yaml: audit_rate, monitor_alpha` | P6 (done on mock + synthetic events) | E1–E6 | `n5.enabled`, `n5.carry_over`, `n5.failsafe`, `n5.audit`, `n5.fingerprint` | violation-window rate, time-to-revoke, labels per recert, fail-safe overhead $ |
| **N1** Verifier-aware certificate | S7, S9 | `verifiers/*` (code_tests, sympy_check, agreement, judge, mock), `calibration/audits`, `calibration/n1`, `calibration/fit` (simulate, verify candidates), `evalkit/verifier_labels`, `evalkit/n1_eval`, `evalkit/n1_sim` | `verifier_labels`, `verifier_audits`, `cert_cells` (verifier_id) | `policy.yaml: max_escalations`, `verifiers.yaml` | P4 (done on mock + simulation) | X-N1 (naive vs PriceCheck-style vs N1) | `n1.verify`, `n1.tier_conditional`, `n1.pairing` | delivered error vs ε, β per (t,v,b), silent-failure rate |
| **N2** Session hysteresis | S4 | `router/session` (step, compaction), `calibration/session_fit`, `calibration/bounds` (HB + WSR), `evalkit/n2_eval` | `sessions`, `turns` | `policy.yaml: session_delta, session_drift_*` | P5 (done on mock + synthetic sessions) | X-N2 (strong-only, pinned, threshold-only, N2; MTRouter later) | `n2.hysteresis`, `n2.handoff_summary` | mean session loss vs ε, switches/session, cache-loss + handoff tokens, drift |
| **N3** Executor lattice | S5, S6 | `router/lattice`, `calibration/ltt_multi`, `executors/solver` | `cert_cells` (executor dim) | `policy.yaml: lattice.*` | P2 (base), P4 (solver β) | X-N3 (joint vs per-stage) | `n3.joint` | certified coverage at cheap executors, net cost |
| **N4** Risk-controlled brevity | S2 (length class), S10 | `concise/length_policy`, `concise/completeness`, `concise/truncation_guard` | `length_audits` | `policy.yaml: concise.*` | P3 | X-N4 (vs R2-Router, heuristic) | `n4.risk_length` | output tokens, omission risk vs ε_len, accuracy per class |
| Base feature: 0–10 score + decimal sub-tiers | S2, S5 | `estimator/*`, `router/boundaries` | `estimator_models` (artifact files) | `models.yaml: tiers[].submodels`, `policy.yaml: boundaries` | P2 | baselines | `router.subtiers` | misroute rate |
| Break-even gate (H1) | S3a, S3b | `router/break_even` | ledger | `policy.yaml: break_even.*` | P5 | X-BE | `be.enabled` | overhead %, net cost on trivial traffic |
| Workspace reuse (H5) | S8 | `workspace/*` | `artifacts` | `policy.yaml: workspace.*` | P5 | X-WS | `ws.reuse` | reuse hit rate, reuse-error rate |

## How N1–N5 depend on each other
```mermaid
flowchart TB
  N3[N3 lattice: defines executor cells] --> N5
  N1[N1 β per tier/verifier: defines verifier dimension of cells,<br/>drives audit allocation] --> N5
  N2[N2 session boundaries: cells per session state] --> N5
  N4[N4 length cells: ε_len certificates] --> N5
  N5[N5 lifecycle: keeps every cell valid under change]
```
- A **cell** is the shared unit of N1–N5: (task_type, executor/model, verifier, score band [, length class][, session state]).
- The calibration engine (P2) produces cells. N5 (P6) maintains them.
- So the cell registry ships in P2 as a skeleton, even though its lifecycle features come in P6.

## How the decimal sub-tier idea fits
`router/boundaries` holds both the tier cut points (b1, b2) and the sub-tier cut points inside each tier. Each sub-tier interval is a score band, and score bands are a cell dimension. The owner's "2.35 vs 2.65 picks the model" is therefore the cell-boundary structure that N5 certifies and N2 switches across.
