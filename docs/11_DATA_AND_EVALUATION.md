# 11 — Data and Evaluation Plan

## 1. Datasets (licenses must be verified before use and recorded here)
| Domain | Dataset | Use | Verifiable | License status |
|---|---|---|---|---|
| Math | GSM8K | Baseline comparability | Yes (numeric) | verify |
| Math | MATH-500 | Harder math, keeps cheap tiers from looking trivially good | Yes (symbolic) | verify |
| Knowledge | MMLU-Pro subset | Knowledge/reasoning MC | Yes (option) | verify |
| Knowledge | MMLU subset | Comparability | Yes | verify |
| Code | HumanEval+ / MBPP+ (EvalPlus) | Code with stronger tests | Yes (tests) | verify |
| Code | LiveCodeBench subset | Contamination-resistant code | Yes | verify |
| Factual | Small retrieval QA set (e.g. NQ-open subset + local corpus) | Retrieval verifier | Partially | verify |
| Chat | Small chat set (synthetic + public sample) | Unverifiable share (H4), brevity | No | verify |
| Multi-turn | CoQA, Multi-IF, MT-Bench-101-style | N2 switch matrix and hysteresis | Partially | verify |
| Router labels | LLMRouterBench | Extra estimator training signal where models overlap | — | verify |

- Contamination note: GSM8K and HumanEval are likely in the training data of modern models. This is recorded as an assumption in [16](16_RISKS_AND_ASSUMPTIONS.md).
- Mixed workload generator: configurable proportions (e.g. 50% simple / 35% medium / 15% hard) and task mix. The generator is seeded.

## 2. Splits (per dataset; frozen before tuning)
| Split | Share | Purpose |
|---|---|---|
| train | 35% | Estimator training |
| audit | 10% | Verifier β/φ estimation (N1) |
| calibration | 25% | Cell certificates / LTT (kept for N5 replay) |
| validation | 10% | Model and threshold selection, tuning |
| test | 20% | **Frozen.** Final numbers only |
| shifted | separate | Different mix/domain, for drift and E4 |

Split hashes are written to `eval/datasets/SPLITS.lock`. The test set is never opened during tuning.

## 3. Label collection (the main label cost)
- Run **every executor** (T1…T3, solver where applicable) on train + audit + calibration + validation, and run every verifier on every output.
- Labels come from automatic correctness: numeric match, option match, or test pass. For chat/open-ended: strong-model reference plus a small human sample to measure judge agreement.
- Dry-run cost estimate first; owner approval before running ([CLAUDE.md](../CLAUDE.md)).

## 4. Setups and baselines
| ID | Setup | Purpose |
|---|---|---|
| A | Strong-only (T3) | Cost/quality ceiling reference |
| A0 | Cheapest-only | Floor |
| B | RouteLLM (mf router), threshold calibrated on validation | Standard external router baseline |
| B2 | Confidence-deferral conformal cascade (Conformal Cascade-style) | Guarantee baseline without verifier |
| B3 | Naive verifier-gated cascade (darrshangovender/cascade-style) | Verifier baseline without blind-spot accounting |
| B4 | PriceCheck-style global-leak certificate | N1 comparison |
| C | Router + concise answers | Isolates N4/brevity |
| D | Full CASCADE | Our system |
| MT-1/2/3 | MTRouter / pinned session / threshold-only switching | N2 comparisons |
| L-1 | R2-Router-style joint model+length | N4 comparison |
| CE-1/2/3 | Static certificate / sliding-window recalibration (DRS-like) / full recalibration (oracle labels) | N5 comparisons |

## 5. Ablations (each removes one component from D)
`-prefilter`, `-break_even`, `-margin_rule`, `-subtiers`, `-n1.tier_conditional`, `-n1.pairing`, `-n2.hysteresis`, `-n2.handoff_summary`, `-n3.joint`, `-n4.risk_length`, `-n5.carry_over`, `-n5.failsafe`, `-n5.audit(targeted→uniform)`, `-n5.fingerprint`, `-ws.reuse`, `-solver`, `-retrieval`, `-concise`.

## 6. Change-event experiments (N5)
These run on a simulated live stream built from held-out pools. Each change is injected at a known time.

| ID | Event | How we inject it | What we expect to see |
|---|---|---|---|
| E0 | None (control) | — | No revocations; false-alarm rate ≤ α |
| E1 | Model version swap in a tier | Switch T2a to a sibling version from the aggregator | Fingerprint detects → revoke → fail-safe → recert via carry-over |
| E2 | Quantization change (local) | T1 Q4 → Q8 (or the reverse) | Same; flip rate likely low → large carry-over savings |
| E3 | Verifier swap | Judge model changed | Revocation of verifier-dependent cells only (localization) |
| E4 | Traffic drift | Mix shifts toward harder/shifted split | Label-free drift → audits → e-process alarm if risk rises |
| E5 | Router self-update | Bandit proposes more aggressive boundaries | Gated: accepted only if certificates pass; else rollback |
| E6 | Silent substitution | Same model name, different model behind it (proxy) | Detected by canary fingerprint and/or e-process; measure delay |

**N5 metrics:**
- fraction of time windows with delivered error > ε (target ≤ δ);
- time to revocation;
- fail-safe cost overhead;
- labels spent per recertification compared with a full recalibration;
- false revocations;
- carry-over rate (1 − flip rate).

## 7. Metrics (all setups)
- Accuracy per task type and per length class.
- Accepted-answer error against ε.
- Net cost per 1k queries (itemized by term).
- Tokens in/out; latency p50/p95.
- Escalation rate; misroute rate.
- Silent-failure rate (wrong and verifier passed); verifier β/φ.
- Router overhead %.
- Reuse hit and reuse-error rate; handoff drift.
- Energy per query and per correct answer (Stage B, MEASURED).

## 8. Statistics and reporting
- Guarantee validity: repeat calibration and test over **R = 20 random re-splits** (excluding the frozen final test). Report the fraction of re-splits where test risk > ε; it should be ≤ δ.
- Point estimates come with **bootstrap 95% CIs** (1,000 resamples). Paired comparisons use paired bootstrap.
- Every run records: git commit, config snapshot, flag snapshot, model fingerprints, prompt-template hashes, price version, seeds, dataset split hashes.
- Results go into `eval/reports/<run_id>/` as Markdown tables + PNG plots. Every number in the paper links to a run id.
