# 16 — Assumptions and Risk Register
(This file is the `ASSUMPTIONS.md` required by the original spec.)

## A. Assumptions (each will be tested or stated openly in the paper)
| ID | Assumption | Where it matters | How we test / mitigate |
|---|---|---|---|
| A1 | Exchangeability between calibration data and live traffic **within an epoch** | All certificates | Shifted split; e-process alarms; N5 epochs |
| A2 | Labels are correct (benchmark labels have known error rates, e.g. some MMLU items are wrong) | ε below the label-noise floor is meaningless | Don't set ε below the estimated label-noise rate; spot-audit labels; report noise |
| A3 | Correctness is a deterministic function of (query, answer) for verifiable tasks | N5 carry-over exactness (Lemma B) | Holds for numeric/MC/test-based tasks; open-ended uses PROVISIONAL carry-over with η-bound |
| A4 | Changes are announced or detectable (fingerprint or e-process) within bounded delay | N5 Theorem A | Measure detection delay in E6; state the undetected-window term explicitly |
| A5 | The calibration set is not used to select/tune a new component before recertifying it on that set | Validity of recertification | Selection uses validation only |
| A6 | Provider prices in `prices.yaml` are accurate at run time | Cost claims | Versioned prices with check date; refuse unknown models |
| A7 | Benchmarks may be contaminated in model training data | Absolute accuracy | Add newer/contamination-resistant sets; report it |
| A8 | Handoff drift measured on the switch-matrix datasets transfers to our sessions | N2 γ calibration | Calibrate on our own multi-turn data where possible |
| A9 | API energy is unknown | Energy claims | Estimates labeled; no API energy savings claimed |
| A10 | Verifier β measured on the audit split is representative | N1 | Exact CIs; UCB used in decisions; N5 audits keep it fresh |

## B. Risk register
L = likelihood, I = impact (H/M/L).

| ID | Risk | L | I | Mitigation | Owner |
|---|---|---|---|---|---|
| R1 | **Scooped:** someone publishes N5- or N1-like work first | M–H | H | Move fast; date-stamped git history; early invention disclosure; re-check protocol ([04](04_PRIOR_ART.md)) | Owner + Claude |
| R2 | Carry-over savings are small (high flip rates on real updates) | M | M | Measure; the kill criterion in [03](03_NOVELTY.md); pivot the N5 claim to monitoring + fail-safe | Claude |
| R3 | Label cost explodes (many cells × hundreds of labels) | H | M | Pooling; coarser cells; G-rel uses the strong model as reference; LLMRouterBench data | Claude |
| R4 | The aggregator silently substitutes models, or its usage fields are unreliable | M | H | Fingerprint probes (this becomes an N5 demo); cross-check token counts locally | Claude |
| R5 | Temperature-0 nondeterminism | H | L | Spurious flips only raise cost; canonical answer extraction; record seeds/versions | Claude |
| R6 | Windows dev constraints (no Docker, weak isolation, 4 GB GPU) | H | M | Subprocess runner with limits; heavy runs on the lab Linux GPU; WSL2 if allowed | Owner |
| R7 | Lab GPU access or specs unknown | M | M | Questions in [19](19_OPEN_QUESTIONS.md); Stage B scoped to the available VRAM | Owner |
| R8 | Estimator register bias (complexity routers biased by writing style) | M | M | Margin rule; uncertainty u; verify instead of trusting the score; failure mining | Claude |
| R9 | Verify-then-stream latency hurts UX | M | L | Route Rail animation; S3b skips verification where certified; live-draft option | Claude |
| R10 | Public disclosure by accident (public repo, demo upload, preprint) | L | H | D-010; `.gitignore`; no remote until attorney OK | Owner |
| R11 | Guarantee misunderstood ("guaranteed correct") | M | M | Wording rules ([02](02_THESIS_AND_CLAIMS.md)); UI shows ε and conditions | Claude |
| R12 | License incompatibility of a pulled component | L | M | License column in [14](14_REUSE_PLAN.md); attorney review | Owner |
| R13 | Model-written code harms the machine | L | H | Isolated runner (D-009); never run with elevated rights; allowlist imports | Claude |
| R14 | Overclaiming in the patent/paper from estimates | M | H | Claim ledger; every number tagged | Claude |
