# 08 — Math, Calibration, and Theorem Targets

Status: these are design-level definitions. Proofs are to be written in P2 (calibration) and P6 (N5). Everything here is a TARGET until it is proven and tested.

## 1. Notation
| Symbol | Meaning |
|---|---|
| x, h | query, session history |
| s(x) ∈ [0,10], u(x) | difficulty score, uncertainty (interval half-width) |
| e ∈ E | executor (solver, retrieval+model, T1a, T1b, T2a, …, T3a) |
| v ∈ V | verifier |
| b | score band (interval between consecutive calibrated cut points) |
| c = (task, e, v, b[, L][, σ]) | **cell**: the unit that gets a certificate (L = length class, σ = session state) |
| λ | policy parameters (cut points, acceptance thresholds, hysteresis gaps, length offsets) |
| Â_λ(x) | delivered answer under policy λ (or ABSTAIN) |
| ℓ(x) = 1 − Y(x, Â) | loss: 1 if the delivered answer is wrong |
| ε, δ | risk limit, failure probability of the guarantee |
| β_{e,v,b} | verifier blind spot: P(V = pass \| ℓ = 1, e, b) |
| φ_{e,v,b} | verifier false-reject rate: P(V = fail \| ℓ = 0, e, b) |
| p_{e,b} | base error rate of executor e in band b |

## 2. Guarantee types
- **G-abs (selective risk):** P(ℓ = 1 \| delivered) ≤ ε.
- **G-rel (excess risk vs strong-only):** P(ℓ_cascade = 1 ∧ ℓ_T3 = 0) ≤ ε. This stays feasible even when the strong model itself errs more than ε.
- **Default proposal: G-rel as the headline, with G-abs also reported.** This is pending owner confirmation in [19](19_OPEN_QUESTIONS.md). Abstention and LOW-ASSURANCE tags are allowed under G-abs.

## 3. Per-cell certification (exact binomial)
For a fixed λ and cell c, let n_c be the number of calibration items delivered through c and k_c the number that are wrong.
- H0_c: R_c > ε. Certify when p_c = P(Bin(n_c, ε) ≤ k_c) ≤ δ_c.
- This is equivalent to the one-sided Clopper–Pearson upper bound being ≤ ε.
- It is valid conditional on n_c under exchangeability, provided λ was not tuned on the same items.

**Why not Hoeffding** (decision D-006): it needs about 8× more data at the same power. Computed 2026-10-02 (MEASURED by script, 80% power, true error = ε/2):

| ε | δ | true error | n per cell, exact binomial | n per cell, Hoeffding |
|---|---|---|---|---|
| 0.02 | 0.10 | 0.010 | 710 | 13,360 |
| 0.02 | 0.05 | 0.010 | 970 | 17,040 |
| 0.05 | 0.10 | 0.025 | **290** | 2,320 |
| 0.05 | 0.05 | 0.025 | 390 | 2,960 |
| 0.10 | 0.10 | 0.050 | 140 | 660 |
| 0.10 | 0.05 | 0.050 | 180 | 800 |

Implication: these counts are **per cell**. Many cells mean many labels. That is why pooling (rare task types borrow from related ones) and N5 carry-over matter.

## 4. Searching over thresholds: Learn-Then-Test (LTT)
- The candidate parameters λ_1 ≺ λ_2 ≺ … are ordered from conservative (expensive) to permissive (cheap).
- **Fixed-sequence testing:** test H0(λ_1), H0(λ_2), … in order at level δ and stop at the first failure. The family-wise error rate is ≤ δ.
- Pick the cheapest λ among those certified.
- Across C cells, use a per-cell δ_c with Σ δ_c ≤ δ (Bonferroni) for a joint guarantee. If every certified cell holds, the traffic-weighted mixture over cells is also ≤ ε.
- N3 lattice: for a multi-dimensional λ, order the lattice along a monotone path (graph-based fixed sequence). The extension to several path orderings is left for P2.

## 5. N1 — verifier-aware acceptance
- Audit split: estimate β_{e,v,b}, φ_{e,v,b} with Clopper–Pearson intervals. Use the UCB of β in decisions.
- Delivered error in a cell with the rule "accept iff pass":
  R = β·p / (β·p + (1−φ)(1−p)).
  This is used for (i) verifier pairing v*(e,b) = argmin_v cost(v) s.t. R_UCB ≤ ε, (ii) online delivered-error estimates, and (iii) N5 audit allocation.
- **The certificate itself is end-to-end empirical** (§3 on the whole generator→verifier→accept pipeline). It does **not** assume verifier and generator errors are independent. This is the difference from PriceCheck's composition assumption.
- Hypothesis C4 is that β varies with e. "Cheap Verifiers" observed a range of 0.12→0.55.
- Implemented pairing (D-043): among verifiers with R_UCB ≤ ε (β_UCB, φ_UCB) from a different model family, pick the one that passes the most correct answers; a verifier that fails everything (β = 0) is therefore not chosen. Escalation rule (D-042): fail → next executor; the last allowed escalation jumps to the strongest; 'not applicable' = fail.
- Candidate order for the fixed sequence: estimated train risk ascending (D-041).

## 6. N2 — session hysteresis
- Smoothed score: s̄_t = α s_t + (1−α) s̄_{t−1}.
- While on tier k: switch up when s̄_t > b_k + γ_up; switch down when s̄_t < b_{k−1} − γ_down.
- Switch-matrix drift: D(m→m') = acc(prefix m, suffix m') − acc(no-switch m').
- Switch cost = handoff tokens + cache-loss tokens, priced from `prices.yaml`.
- Calibration units are **sessions**. Per-session loss is ℓ_S = (1/T) Σ_t ℓ_t ∈ [0,1].
- Certify E[ℓ_S] ≤ ε with a bounded-mean test: a betting confidence bound (Waudby-Smith–Ramdas) or Hoeffding–Bentkus, over the LTT-ordered γ grid.

## 7. N5 — self-healing certificates
**Dependencies.** deps(c) = {executor fingerprint, verifier fingerprint, estimator version, router/boundary version, policy hash, prompt-template hash}.

**Epoch.** An epoch is a maximal time interval during which deps(c) is unchanged and no alarm fires. Assumption A1: exchangeability holds within an epoch.

**Revocation.** A change event in component j revokes every c with j ∈ deps(c).

**Fail-safe map.** F(c) = the cheapest CERTIFIED c' that dominates c (stronger executor, or the same executor with a stronger verifier). If none exists, the answer is LOW-ASSURANCE or abstains (per policy). Revoked cells serve no traffic, so delivered risk is a mixture over certified cells only.

**Lemma B (carry-over exactness).**
- Let Y(x, a) be a deterministic correctness function, and let Eq be **sound** for Y: Eq(a, a') ⇒ Y(x, a) = Y(x, a').
- Then for every calibration item where Eq(a_old, a_new) holds, Y_new = Y_old. Recertifying with carried labels plus fresh labels on the flip set gives *exactly* the statistic that full relabeling would give.
- So the new certificate is as valid as a fresh calibration, provided the calibration set was not used to select or tune the new component.
- Sound Eq per task:
  - math: canonical numeric/symbolic equality using the same extractor as Y;
  - multiple choice: same option;
  - code: identical program, or reuse of the automated tests (labels are free anyway).
- Open-ended: Eq is only approximate (NLI or judge equivalence). Carried labels are then PROVISIONAL, and we add an audited carry-over error bound η: inflate k by the UCB of η·n_carried.
- Nondeterminism produces spurious "flips" (same correctness, different text). These only **add** labeling cost; they never weaken the guarantee.

**Proposition C (cost).** For flip rate f on n calibration items, E[new labels] = f·n + A, where A is the audit budget. Full recalibration costs n. Savings = (1−f)·n − A. These must be MEASURED in E1–E6.

**Monitoring (alarm side).**
- For each certified cell, audited live labels ℓ_1, ℓ_2, … arrive at rate ρ_c.
- e-process for H0: E[ℓ] ≤ ε: K_n = Π_i (1 + λ_i (ℓ_i − ε)), with predictable λ_i ∈ [0, 1/(1−ε)).
- Under H0, K is a non-negative supermartingale. By Ville's inequality, P(∃n: K_n ≥ 1/α) ≤ α. This bounds false alarms.
- An alarm creates a change event of kind `eprocess`, which revokes the cell.
- Detection delay scales roughly as O(1/(ρ_c Δ²)) for a risk jump of size Δ. This is a TARGET to verify.

**Theorem A target (honest form).**
- With probability ≥ 1 − δ_cert − α_mon, every CERTIFIED cell has risk ≤ ε at all times, **except** during undetected-change windows.
- Expected undetected-window length is bounded by the fingerprint probe interval (for announced or fingerprintable changes) or by the e-process detection delay (for silent changes).
- The paper must state this exception explicitly. It cannot be dropped without assuming every change is detected instantly.

**Audit allocation (gets around the "Cheap Verifiers" conservation law).** Allocate the audit budget across cells in proportion to traffic_c × (β_UCB − β_LCB)_c × severity_c. Audits are exogenous labels (ground truth / strong reference / human), so in-loop verifier blindness cannot hide degradation from the e-process.

**Gated self-improvement.** A proposed router/memory update λ' is applied only if, for every affected cell, the certificate under λ' passes on held-out or replayed data (with carry-over where possible). Otherwise it is rolled back. This is a high-confidence policy-improvement test.

## 8. N4 — risk-controlled brevity
- Length classes are ordered L0 < L1 < L2 < L3.
- Omission loss: ℓ^om_L(x) = 1[the answer at L is wrong, or misses a key fact from the reference/key-fact list].
- Rule: start from the predicted class L̂(x) shifted by an offset o (λ = o). Deliver at max(L̂+o, the smallest L whose cell (task, L) is CERTIFIED at ε_len).
- Calibrate o with fixed-sequence LTT.

## 9. Margin rule and break-even
- Margin: if |s − b| < u for the nearest cut point b, go up one tier or force verification. The u-interval comes from an ensemble or conformal regression.
- Break-even (S3a): bypass orchestration when E[savings | cheap features] < C_est + C_verify + λ_L·T_overhead. The full formulas are in [12](12_COST_ENERGY_LEDGER.md).

## 9b. As implemented in P2 (2026-10-02)
- Family = task type, or the pool of types with < 100 calibration items. δ_family = δ / #families.
- Candidates are all non-decreasing cut-point vectors on a 0.25 grid (861 for 3 executors).
- They are ordered by TRAIN-split mean cost, most expensive first, then fixed-sequence tested on the calibration split.
- The cheapest certified candidate is chosen, falling back to strongest-only.
- The margin rule is applied inside both calibration and serving.
- Cells inherit the family certificate (D-029).

## 10. Proofs and checks to write
- [x] P2: family-level validity under fixed-sequence LTT + Bonferroni. Synthetic tests pass: worst-case null, FWER, and 40-calibration end-to-end. Written proof still to do in the paper.
- [x] P4: end-to-end N1 certificate needs no independence assumption (argument), plus a simulation showing a composed-independence bound fails under correlation. DONE 2026-10-02: the certificate is the §3 test on the delivered answer of the whole route->verify->escalate pipeline; `cascade simulate-n1` shows global-beta composition violating in 75% of seeds at ρ=1 while N1 violates in 0% (SYNTHETIC; D-041..D-043)
- [x] P5: session-level bounded-loss certificate for N2. DONE 2026-10-02: Hoeffding–Bentkus and WSR betting p-values (Bonferroni-combined), fixed sequence over (α, γ), fallback strongest after turn 1 (D-047). Validity of both p-values checked by simulation (type-I 0 at the boundary; power ~0.8 at n=300, true risk 0.02)
- [x] P6: Lemma B, Proposition C, Theorem A (with the detection-delay term) + simulation. DONE 2026-10-03 as mechanism + measurement on mocks: Lemma B implemented with sound Eq per grader (tests check Eq => same grade); Proposition C measured (flip sets 24-573 of 941); e-process validity (0.75% false alarms at α=5%) and detection delays (74 audits median at 15% risk); undetected windows = probe interval or e-process delay (E6m: 83 vs 1,061 steps). Formal write-up of Theorem A goes to the paper (P9)
- [ ] Test every bound on synthetic data with known truth before using it on real data
