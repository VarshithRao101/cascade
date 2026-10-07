# 03 — Novelty Points N1–N5

The search was done on 2026-10-02. Prior-art links are in [04_PRIOR_ART.md](04_PRIOR_ART.md), formal definitions in [08_MATH_AND_CALIBRATION.md](08_MATH_AND_CALIBRATION.md), and where each point lives in the system in [05_NOVELTY_SYSTEM_MAP.md](05_NOVELTY_SYSTEM_MAP.md).

## Summary and ratings
Ratings are an informed judgment from 2026-10-02, not measurements. The scale is 0–10.

| ID | Name | Role | Novelty | Provable | Patent | Paper | Scoop risk | Overall |
|---|---|---|---|---|---|---|---|---|
| **N5** | Self-Healing Risk Certificates | **Lead** | 7.5 | 7 | 7 | 8 | Med–High | **7.5** |
| N1 | Verifier-aware, tier-conditional certificate | Enabler | 6 | 8 | 5 | 7 | High | 6.5 |
| N2 | Session-level risk control with calibrated hysteresis | Enabler | 7 | 6 | 6 | 7 | Medium | 6.5 |
| N3 | Unified risk lattice across executors | Support | 4 | 8 | 3 | 4 | Low | 4.5 |
| N4 | Risk-controlled brevity | Support | 6 | 6 | 4 | 6 | Medium | 5.5 |
| — | Owner's base idea (0–10 score, decimal sub-tier, concise answers) | Feature | 2 | — | — | — | — | Product value 8 |

Overall project novelty: **about 6.5–7/10**. That is publishable at a solid venue if executed well; it is not field-changing. It goes up with speed, a clean N5 theorem, and a live model-swap demo.

---

## N5 — Self-Healing Risk Certificates (LEAD)

**One line:** Error guarantees for routed LLM systems should not be calibrate-once snapshots. CASCADE splits the guarantee into cells, revokes a cell automatically when anything it depends on changes, routes revoked traffic one tier up (fail-safe), and recertifies at a label cost proportional to the number of answers that actually changed.

**The problem (the gap)**
- Conformal routing and cascades (Conformal Cascade, RouteNLP, Conformal LLM Routing, BalanceRAG, PriceCheck) calibrate once and assume exchangeability. RouteNLP reports violations of up to 8.1% against a 5% target under shift.
- In practice, models change behind the same name (provider updates, aggregator substitution). Routers self-update, verifiers are models that change too, and traffic drifts.
- "Cheap Verifiers, Large Blind Spots" (2026-09) shows a cascade's own metrics read a flat 3% while true error rises to 32%. Its conclusion is that reliability *cannot be read from the cascade's own verifier*. It offers no fix.
- "No Universal Signal…" (2026-08) shows that per-sample regressions after a model update cannot be predicted reliably from signals.
- DRS (2026-09) handles drift with sliding windows and shadow audits, but gives **regret** bounds, not a risk certificate, and it discards old evidence instead of carrying it over.
- Anytime-valid CRC (2026-02) and CSA (2026-05) give the statistical tools, but they assume a continuing label stream and say nothing about routing or model swaps.

**Mechanism**
1. **Cells.** A cell is c = (task_type, executor/model, verifier, score band). Each cell holds a certificate: ε, δ, the evidence (n, k), the threshold, the fingerprint of every dependency, and a state in {CERTIFIED, PROVISIONAL, REVOKED, UNCERTIFIED}.
2. **Change detection.** These events trigger revocation:
   - (a) a model fingerprint change, detected by canary prompts at temperature 0 plus provider-reported version fields;
     *Refinement (D-077, measured 2026-10-03):* real API models answer canaries non-deterministically and silently switch backends behind one model name (38 provider fingerprints for one name), so the behavioral check is STATISTICAL: a baseline of repeated probes gives each canary a flip rate (Jeffreys mean), a new probe is a change only if its flip count is improbable under a Poisson-binomial null (p <= 0.01), truncated answers are excluded, and every passing probe joins the baseline (detection power grows with use). Candidate dependent claim: noise-calibrated, self-tightening behavioral fingerprint that triggers the localized revocation.
   - (b) a verifier version change;
   - (c) a router or strategy-memory update;
   - (d) a price or config change that affects routing;
   - (e) an **e-process alarm** on audited delivered error;
   - (f) a label-free drift signal (score distribution, escalation rate, verifier pass rate). This only triggers an audit, never a revocation by itself.
3. **Revocation.** Only the dependent cells are revoked. This is localized by the cell's dependency fingerprints.
4. **Fail-safe routing.** Traffic that would land in a REVOKED cell goes to the nearest CERTIFIED cell above it (tier+1, or a stronger verifier). If nothing certified exists, the answer is delivered with a LOW-ASSURANCE tag or the system abstains, depending on policy. Quality is protected and cost temporarily rises. The ledger records this cost under `failsafe_overhead`.
5. **Recertification by replay and carry-over.** Replay the stored calibration prompts on the changed component.
   - Where the new answer is equivalent to the old one (exact match or task-specific equivalence: numeric equality for math, same choice for multiple choice, same test outcomes for code), the old correctness label is **carried over at no labeling cost**. This is exact for tasks whose correctness is a function of the answer.
   - Only the **flip set** needs new labels.
6. **Targeted audits.** An external audit budget (ground truth, the strong reference, or a human) is allocated to the cells with the highest blind-spot uncertainty and traffic share. This is the exogenous signal that gets around the "Cheap Verifiers" conservation law.
7. **Gated self-improvement.** Router and strategy-memory updates are proposed, shadow-evaluated, and applied only if a high-confidence test shows each affected cell stays ≤ ε. Otherwise they are rolled back.

**Formal target** (details in [08](08_MATH_AND_CALIBRATION.md) §7):
- **Theorem A (time-uniform validity):** P(∃t: delivered error of any CERTIFIED cell > ε) ≤ δ, under (i) exchangeability within the epochs between change events and (ii) every change being either announced or caught by fingerprint or e-process within bounded delay.
- **Lemma B (carry-over exactness):** If correctness is a deterministic function of (query, answer) and the answers are equivalent, the labels are identical.
- **Proposition C (cost):** Expected recertification labels = |flip set| + audit budget, which is O(f·n + log(1/δ)/ε) instead of O(n) for full recalibration.

**Experiment** (E1–E6 in [11](11_DATA_AND_EVALUATION.md)):
- Inject change events mid-stream: a model version swap, a quantization change, a verifier swap, traffic drift, a router self-update, and silent aggregator substitution.
- Compare against: a static certificate, a sliding-window recalibration (DRS-like), full recalibration (oracle cost), and no-certificate cascades.
- Plot delivered error over time, time to revocation, fail-safe cost, and labels spent.

**Ablations:**
- `n5.carry_over=false`: forces full relabeling, to measure what carry-over saves.
- `n5.failsafe=false`: keeps routing to revoked cells, to measure the violations it prevents.
- `n5.audit=uniform`: uniform audit allocation instead of blind-spot-targeted.
- `n5.fingerprint=false`: relies on the e-process only, to measure detection delay.

**Kill criterion:** If carry-over saves less than about 30% of labels on realistic model updates (flip rates turn out large) **and** fail-safe routing costs more than full recalibration over a realistic horizon, the N5 contribution is reduced to the monitoring framework and we report that honestly.

**Patent angle (draft for the attorney):** A method in which a processor maintains per-cell risk certificates with dependency fingerprints; detects a change event; revokes the dependent cells; reroutes queries mapped to revoked cells to a certified higher-tier executor; replays stored calibration inputs on the changed component; reuses prior correctness labels for equivalent outputs; requests labels only for non-equivalent outputs and for audit-allocated samples; and reissues certificates when an exact binomial / e-value test passes. Technical effect: fewer labeling and compute operations, with continuous reliability.

**Scoop watch:** Re-check arXiv for "certificate", "recertification", "model update" + "routing" before P6 and before submission. (Not yet re-run at P6: open item Q26.)

**Status 2026-10-03 (P6, mock world + synthetic events, NOT research results):** all seven mechanisms implemented. Static certificates violated ε in 3/20 (E1), 12/20 (E3) and 16/20 (E6m) windows after a change; N5 kept 0/20, 1/20, 0/20 at 1.14-1.30x cost. Carry-over needed 24-573 labels instead of 941 (97% to 39% savings, shrinking with change size). Silent swaps are caught by canary probes (83 steps); the e-process alone is slow (1,061 steps at 20% audits). Kill criterion (savings < 30% AND fail-safe cost > full recalibration) not triggered on mocks; decide on real model updates.

**Status 2026-10-05 (REAL model outputs, MEASURED; docs/24):** silent swaps between the four real models replayed from the 10,583-label matrix (`cascade n5-real`). The 16 built-in canaries could not detect any swap (identical answers from competent models); **data-driven canaries** (audit items where the deployed models disagree, D-083) detected all four (p = 1.5e-9 to 0.0014). Carry-over recertification needed 22-27% of a full recalibration's labels (73-77% saved). Certificates stayed within eps in every swap because N1's verify-and-escalate absorbed the change (static 0.5%, fail-safe <= 1.1%, recert <= 1.9%), so on these comparable models the harm a static certificate suffers is small; a harmful real swap is still to be shown (live Gemini test). Noise-calibrated behavioral test (D-077): 0 false alarms in 4 real probes per model. Measured motivation: one model name served by several backends (38 system fingerprints, hidden input-token overhead on ~78% of calls). Candidate dependent claims: data-driven canary selection; noise-calibrated, self-tightening behavioral baseline.

---

## N1 — Verifier-aware, tier-conditional certificate (ENABLER)

**One line:** The acceptance test and the certificate account for the verifier's miss rate β, measured separately per (generator tier, verifier, score band). Each tier is paired with the verifier that minimizes correlated misses.

**Gap**
- "Cheap Verifiers" measures β and finds it rises from 0.12 to 0.55 as the student model gets stronger, but builds no guarantee on it.
- "Partially Correlated Verifier Cascades" models correlated misses theoretically, with no calibration procedure.
- **PriceCheck (2026-09-27)** certifies selective risk using "leak" (false-agree) rates of label-free checks. However:
  - it prices checks globally, not conditioned on the generator tier;
  - it does no model routing or escalation across tiers;
  - it handles single turns only;
  - its composition assumes stages are conditionally independent, a cost its authors acknowledge.
- Conformal Cascade uses no verifier at all.

**Mechanism**
- **Audit split.** For each (tier t, verifier v, band b), estimate β(t,v,b) = P(pass | wrong) and φ(t,v,b) = P(fail | correct), with exact confidence intervals.
- **Pairing.** Pick the verifier for each tier to minimize β at the given cost. Prefer verifiers from a different model family or of a different kind (solver, tests, retrieval) to decorrelate misses.
- **End-to-end certification.** Delivered error is certified on the full pipeline (generator → verifier → accept rule) using labeled calibration data. Correlation is therefore captured empirically, with no independence assumption. β is used for verifier selection, acceptance thresholds, audit allocation (N5), and online estimates of delivered error.

**Experiment:**
- Naive verifier-gated cascade (darrshangovender-style) vs PriceCheck-style global leak vs N1.
- Measure delivered error against ε, coverage at cheap tiers, and β heterogeneity across tiers.

**Ablations:** `n1.tier_conditional=false` (global β), `n1.pairing=false` (fixed verifier), `n1.verify=false` (no verification online).

**Status 2026-10-02 (P4, NOT research results):** mock world: naive cascade violates ε in 40/40 re-splits; global-beta and N1 both hold, global-beta cheaper (negative for N1 on cost). Controlled simulation: global-beta composition violates in 75% of seeds at full miss-error correlation, N1 in 0%. The real-data verdict on the kill criterion waits for real labels.

**Status 2026-10-05 (REAL models, MEASURED; docs/24):** on 366 validation items N1 reaches 92.1% accuracy (strong-only 91.0%) at 42% of strong-only cost, +1.7 points over RouteLLM-bert at matched cost (D-084). Over 20 re-splits N1 had 0/20 exceedances and 0 significant violations, while the global-beta composition (pooled blind spot, prior-art style) had 10/20 with 2 statistically significant violations; across five runs global-beta was significantly invalid 1-3 times each, N1 never. The kill criterion is NOT triggered: tier-conditional pairing is needed for a valid certificate on real models. New free verifiers (D-082): differential-testing code agreement (halves the code blind spot) and composite checks.

**Kill criterion:** If β does not vary across tiers in our setting and the global-leak version matches N1, then N1 collapses into PriceCheck. We cite it and keep N1 only as an engineering component.

### N1c — Certified free tie-break voter (extension of N1/N5; added 2026-10-06, D-089)

**One line:** When the two cheap answers disagree, a free local model votes; the 2-of-3 answer is delivered instead of paying the strongest model, and this path is part of the end-to-end certificate, chosen per family by calibration and revoked automatically if the voter changes.

**What is NOT new (cite, do not claim):** majority voting / self-consistency over several samples or models (e.g. self-consistency, Wang et al. 2022); cost-saving LLM cascades with self-verification or scoring (e.g. FrugalGPT 2023, AutoMix 2023); panels of judges (see docs/04, "Nine Judges, Two Effective Votes"). **Prior-art search done 2026-10-07 (docs/04):** cheap-model consensus/voting BEFORE escalation is prior art (MoT cascades ICLR 2024, Semantic Agreement EMNLP 2025, CascadeDebate 2026-04, LLMs-as-a-Jury 2026-07); none found that makes the vote path part of a statistical risk certificate or ties the voter to certificate revocation. So the MECHANISM is not claimable; only the certification + N5-dependency combination below remains a (narrow) candidate.

**Candidate novel combination (for the attorney):**
- the vote is a certifiable mode of the verify-and-escalate path: offered only when every calibration item that can reach a vote has a recorded vote, and kept per family only if the fixed-sequence test certifies it (no independence assumption between voter and cheap models);
- the voter (model + prompt) is a dependency of exactly the cells whose path can reach a vote (N5): a changed voter revokes those cells and routes their traffic one step up;
- the voter runs locally at zero API cost, so the cost the certificate absorbs moves from the strongest API model to local compute (energy is ledgered as an estimate).

**Measured (MEASURED, validation n=366, `runs/snap_20261006c`, 3B voter on a laptop GPU):** 91.3% at $0.99/1k vs strong-only 91.0% at $3.77 (74% cheaper; N1 without the vote: 91.8% at $1.30); 0/20 re-split exceedances; certification chose the vote for math, factual and code. Cost of the vote: silent failures 3.3% -> 6.0% and -0.5 pts accuracy, all inside eps. Ablation flag: `tiebreak` absent from models.yaml (or `TIEBREAK_DEFAULT=False`).

**Kill criterion:** if a stronger voter does not lower cost further at equal accuracy, or the prior-art search finds certified voting in cascades, N1c stays an engineering component (not a claim).

**Verdict 2026-10-07:** kill criterion NOT triggered (no certified voting found), but the mechanism is prior art. N1c is at most a narrow DEPENDENT claim under N1/N5 (certified vote mode + voter as a revocation dependency), never an independent one; the attorney decides. The stronger-voter test (lab GPU) is still open.

---

## N2 — Session-level risk control with calibrated hysteresis (ENABLER)

**One line:** In a conversation, the model chosen at the start uses entry boundaries. Later switches use separate up/down boundaries whose hysteresis gap is calibrated from measured handoff drift and cache loss, so the per-turn certificate also holds after switches.

**Gap**
- MTRouter optimizes multi-turn cost with no guarantee.
- The switch-matrix paper and Handoff Tax measure drift but build no guarantee.
- Session pinning is a heuristic.
- SWRouter does window routing.
- No work we found certifies per-turn risk with switch-aware boundaries.

**Mechanism**
- Smoothed session score s̄_t.
- Switch up when s̄_t > b_k + γ_up; switch down when s̄_t < b_k − γ_down.
- γ is calibrated from the switch matrix (prefix influence × suffix susceptibility) and from cache-loss cost.
- Switches use a compact handoff summary, sized to the smallest context window among candidates, and its tokens are charged to the ledger.
- Calibration units are **sessions**, not turns, to respect within-session dependence.

**Experiment:** Multi-turn sets (CoQA, Multi-IF, MT-Bench-101-style). Compare against MTRouter, threshold-only switching, pinned sessions, and no-switch. Measure per-turn violation, switches per session, net cost, and drift.

**Ablations:** `n2.hysteresis=false` (γ=0), `n2.handoff_summary=false` (full history).

**Kill criterion:** If calibrated γ gives no gain over pinned sessions at equal risk, N2 becomes a measurement section, not a claim.

**Status 2026-10-02 (P5, NOT research results):** implemented end to end. Mock world with SYNTHETIC drift: per-turn routing violates ε inside sessions in 20/20 re-splits (the problem N2 targets is real under drift), but N2 could not certify with 196 sessions and pinned sessions were as safe and cheaper, so the kill criterion currently applies on mocks. Decide on real multi-turn data with a measured switch matrix.

---

## N3 — Unified risk lattice across executors (SUPPORT)

**One line:** Thresholds for the solver, retrieval, local model, mid tier, and strong tier are calibrated jointly as one lattice of operating points, using fixed-sequence LTT. Exact solver results carry an audited β≈0 and short-circuit the cascade.

**Gap:** BalanceRAG does this jointly for two branches (LLM-only, RAG). We extend it to K heterogeneous executors with escalation and verification.

**Ablation:** `n3.joint=false` (per-stage calibration). **Kill criterion:** no coverage gain → fold into engineering.

---

## N4 — Risk-controlled brevity (SUPPORT)

**One line:** The estimator proposes a length class L0–L3. The system delivers the **shortest class whose certified omission/error risk is ≤ ε_len**, and longer only when that certificate fails. The truncation guard continues generation when `finish_reason=length`.

**Gap:** R2-Router selects model and length budget jointly, without any risk guarantee. Chain of Draft and TALE compress reasoning without certification.

**Ablation:** `n4.risk_length=false` (heuristic length class). **Kill criterion:** if omission labels prove unreliable (low agreement between labelers), report it as a limitation and keep the length policy as a feature.

**Status (2026-10-02, P3, MOCK):** implemented and certified.
- −47% output tokens vs always-L3, with 0.8% excess omission (ε_len 5%) and 0 violations in 20 re-splits.
- vs the default prompt it is +16% tokens, a mock artifact. **To be re-measured on real models.**

---

## The owner's base idea, as a feature
- Score s ∈ [0,10] with uncertainty u.
- Bands normal / medium / hard map to tiers T1 / T2 / T3, with calibrated boundaries b1 < b2.
- **Sub-tier decimals:** within a tier, finer calibrated cut points pick between models of that tier (e.g. 2.35 → T1a, 2.65 → T1b). These cut points are cell boundaries, so the decimal idea becomes part of N5's cell structure and N2's switching boundaries.
- Concise answers come from N4.

## Rejected or deferred candidates
These were considered during the search and found taken or too crowded:
- label-free judge accuracy (Dawid–Skene / judgepanel);
- anytime-valid monitoring alone;
- budget-split risk across agent steps (trajectory-risk certification);
- per-query precision routing (MoBiQuant, token-level);
- context-selection routing (SWRouter, DyCP);
- "strong decides, cheap explains" (close to LLM Shepherding);
- conformal off-policy routing (COPP, BaRP).

These could become extensions later; they are not claims.
