# 24 — Measured results (real models)

Every number here is MEASURED on real API models (MôtAPI gateway, 2026-10-03 to 10-05), from the
label matrix and its frozen snapshots under `runs/`. Nothing is estimated unless marked. The
frozen TEST split has not been touched; these are validation-split results.

## FINAL (2026-10-07, data frozen by the owner, D-096; served as setup D, D-097)

Snapshot `runs/snap_20261007b` = main DB `runs/cascade.db` (calibration hash 9b384e2311e0ad33,
policy pol-9e78d95925). 11,750 of 12,020 labels: t1a, t1b, t3a complete (3,005 each); t2a 2,735
(270 missing: 242 train, 16 calibration, 7 validation, 5 audit; MôtAPI's grok was down all day and no
free route existed). Calibration uses items answered by all executors (925 calibration, 366 validation).
All improvements D-085..D-090 on; local tie-break qwen2.5:3b on the laptop GPU.

| Method (validation n = 366) | Accuracy | Excess vs strong | $ per 1k | Escalated | Silent failures |
|---|---|---|---|---|---|
| Strong-only (A) | 91.0% | 0.0% | 3.770 | - | - |
| D-lite (routing only) | 89.9% | 2.5% | 2.256 | - | - |
| Global-beta (prior-art style) | 88.5% | 4.9% | 0.179 | - | - |
| **CASCADE N1 + tie-break** | **91.0%** | **2.5%** | **0.975** | 7.4% | 6.3% |

- **74% cheaper than strong-only at equal accuracy.** Certified: code (n=135, k=1, p=0.008),
  factual (n=336, k=3), math (n=454, k=3); 10 cells.
- Re-splits (20): N1 0 raw / 0 significant exceedances (median cost 0.34 of strong-only);
  global-beta 15 raw / 1 significant; D-lite 1 raw / 0 significant.
- vs RouteLLM-bert at matched (<=) cost: +1.6 pts (eps 0.01, 92.1%), +1.4 (eps 0.02, 92.3%),
  +1.6 (eps 0.05), **-0.8 (eps 0.10)**, 0.0 (eps 0.15).
- N5 real swaps: data canaries detect 4/4 (p <= 0.0014); recert labels 73-78% saved. Negative:
  in swap t1a<-t1b the fail-safe map gave 4.1% excess vs 3.3% static (both inside eps).
- Live (2026-10-07, setup D served): math/MCQ to cheap tiers at ~$0.00005 each (certified), code to
  the strongest, uncalibrated (poem) and severity-floor (medical) questions to the strongest.
- Consistency of grok-4.6 across providers (for the missing labels): OpenRouter 17/18 same grade,
  kie.ai 9/9 same grade and answer (D-094, D-096).
- Hidden provider cost observed (paper, cost accounting): kie.ai billed requests the client had
  abandoned (timeouts) ~10 minutes later; a client-side ledger cannot see this.

The sections below are the history that led here (earlier snapshots, kept for the paper's ablations).

## Setup

| Item | Value |
|---|---|
| Executors | t1a deepseek-v4-flash, t1b minimax-m3 (cheap); t2a grok-4.6 (mid); t3a gpt-6-astra (strong) |
| Datasets | GSM8K, MATH-500, MMLU-Pro, HumanEval+, MBPP+ (splits: train / calibration / audit / validation; test frozen) |
| Labels | 10,583 graded answers (88% of the 12,020 planned); 924 calibration, 366 validation, 370 audit, 932 train items answered by all four executors |
| Guarantee | G-rel: P(excess error over strong-only > eps) <= delta, eps = 5%, delta = 10% |
| Verifiers (free) | visible tests, SymPy arithmetic, agreement with t1a / t1b (code: differential testing, D-082), composites (D-082) |
| Snapshot | `runs/snap_20261005` (labels of `runs/snap_20261004c` + D-082 verifiers) |

## Headline (validation, n = 366)

| Method | Accuracy | Excess vs strong | $ per 1k queries |
|---|---|---|---|
| Strong-only (A) | 91.0% | 0.0% | 3.770 |
| Cheapest-only (A0) | 88.8% | 4.6% | 0.129 |
| RouteLLM-bert, best point at matched cost | 90.4% | 2.5% | 1.494 |
| **CASCADE N1 (eps 5%)** | **92.1%** | **0.5%** | **1.590** |

CASCADE N1 is more accurate than always using the strong model, at 42% of its cost, and
+1.7 points more accurate than RouteLLM at matched cost (D-084). RouteLLM never exceeds 91.0% at
any threshold.

## Guarantee validity (20 random re-splits of calibration + validation)

| Method | Realized excess > eps | Statistically significant violations | Median cost vs strong |
|---|---|---|---|
| D-lite (routing only, no verification) | 2/20 | 0 | 0.77 |
| Global-beta (prior-art style: pooled verifier blind spot) | 10/20 | **2** | 0.09 |
| **N1 (tier-conditional verifier pairing)** | **0/20** | **0** | **0.46** |

The pooled ("global beta") approach breaks its promise with statistical significance; N1 never
did. Across five successive runs (869 to 10,583 labels) global-beta had 10-18 raw exceedances out
of 20 with 1-3 significant violations, while N1 had 0-2 raw and 0 significant.

## N5 on real model outputs (D-083, `cascade n5-real`)

Silent swaps replayed from the label matrix (old executor silently serves the new one's real answers).

| Swap (old <- new) | Built-in probe p | **Data-canary p (flips)** | Excess static / fail-safe / recert | Recert labels (carry-over / full) |
|---|---|---|---|---|
| t1a <- t1b | 1 (missed) | **1.5e-9 (32/48)** | 0.5% / 1.1% / 0.5% | 208 / 924 (77% saved) |
| t2a <- t1b | 0.053 (missed) | **0.0014 (22/48)** | 0.5% / 0.5% / 1.1% | 245 / 924 (73% saved) |
| t1b <- t1a | 1 (missed) | **1.5e-9 (32/48)** | 0.5% / 0.5% / 1.6% | 208 / 924 (77% saved) |
| t2a <- t1a | 0.053 (missed) | **8.4e-9 (31/48)** | 0.5% / 0.5% / 1.9% | 227 / 924 (75% saved) |

- Fixed easy canaries cannot tell two competent models apart; data-driven canaries (items where
  the deployed models disagree) detect every swap.
- Carry-over recertification needs 22-27% of the labels of a full recalibration.
- Real-world motivation, measured: the provider served one model name from at least two
  backends (38 different system fingerprints; ~78% of calls billed ~2,000 hidden input tokens).
- Behavioral probes on the real models with the noise-calibrated test (D-077): 4 probes per
  model, 0 false alarms (the exact-hash method would have fired for 3 of 4 models).

## Ablations (each novelty must show a measured gain)

| Component | Off -> On | Measured gain | Status |
|---|---|---|---|
| N1 verify+escalate with tier-conditional pairing | D-lite -> N1 | cost 0.77 -> 0.46 of strong-only; exceedances 2/20 -> 0/20 | **justified** |
| N1 tier-conditional vs pooled blind spot | global-beta -> N1 | 10/20 (2 significant) -> 0/20 | **justified** |
| D-082 differential code agreement | visible tests -> agreement | wrong code accepted 68% -> 33% (t1a) | justified as a verifier; code still not certifiable for cheap tiers |
| D-082 composite verifiers | single -> composite | N1 exceedances 2/20 -> 0/20 at equal cost | small, keep |
| D-085 ladder pruning | full ladder -> train-pruned | $1.58 -> $1.37/1k (-13%), 92.1% -> 91.8% (-1 item), 0/20 exceedances kept; code certified for cheap tiers for the first time (thin margin) | **justified** (re-confirm on test split) |
| D-086 skip doomed checks + D-087 code tests v2 | on top of D-085 | $1.37 -> $1.30/1k, accuracy 91.8% unchanged, silent failures 3.6% -> 3.3%; re-splits 1/20 raw (0 significant, within delta) | **justified** (cost only; re-confirm on test split) |
| D-089 local tie-break (qwen2.5:3b, laptop GPU) | off -> certified per family | $1.30 -> $0.99/1k (74% below strong-only), 91.8% -> 91.3%, silent failures 3.3% -> 6.0%, re-splits 0/20 | **justified** (cost; stronger voter should recover accuracy) |
| N5 data canaries | built-in -> data | 0/4 -> 4/4 swaps detected | **justified** (false-alarm rate of data canaries not yet measured) |
| N5 carry-over recertification | full -> carry-over | 73-77% fewer labels | **justified** |
| N2 session hysteresis | - | not measured on real models (needs a paid switch-matrix run) | unproven |
| N4 certified brevity | - | not measured on real models (needs paid length labels) | unproven |

## Known limits (report them)

- Code (before D-085): no cheap executor certified. With D-085 ladder pruning (mid tier removed for code) the
  cheap verify+escalate route certifies, but only just (p = 0.0326 vs 0.0333).
- Code (history): no cheap executor certifies (it errs on ~20-25% of code; the best free checker still
  accepts ~1/3 of those), so code is served strong-only. Honest model limit, not a checker bug.
- Benchmarks are easy for today's models: cheapest-only is within ~2 points of strong-only.
- 366 validation items: accuracy differences of ~1-2 points are within noise.
- One provider; four models. A second provider (Gemini) is planned.
- Silent failures (verifier accepted a wrong answer): 10 of 366 (2.7%); 8 of them are items the
  strong model also gets wrong (two cheap models agreeing on a hard item), so escalation could not
  have helped. True excess over strong-only: 2 of 366 (0.5%).
- Latency not measured cleanly (every run shared throttled keys).
- MôtAPI banned the free accounts used for labelling (D-081, D-092). Final: 270 t2a labels missing (D-096); the
  certificate uses complete items only.

## Ablation summary (2026-10-16): every component, off -> on, measured

| Component (flag) | Off -> On | Measured effect | Data | Verdict |
|---|---|---|---|---|
| N1 verify-and-escalate with tier-conditional pairing | routing only (D-lite) -> N1 | $2.26 -> $0.98/1k at 89.9% -> 91.0%; re-split exceedances 1 -> 0 | real, validation n=366 | keep |
| N1 tier-conditional vs pooled blind spot | pooled -> per tier | 15/20 raw (1 significant) -> 0/20 exceedances | real, 20 re-splits | keep (novelty weakened by 2609.01345 / 2607.13918) |
| D-085 ladder pruning | full -> pruned ladders | $1.58 -> $1.37/1k | real | keep |
| D-086/087 skip doomed checks + code tests v2 | on top of D-085 | $1.37 -> $1.30/1k | real | keep |
| D-089 local tie-break voter | off -> certified per family | $1.30 -> $0.99/1k; silent failures 3.3% -> 6.0% | real | keep (narrow claim) |
| N5 data canaries (D-083) | fixed probes -> data canaries | swaps detected 0/4 -> 4/4 | real recorded answers | keep |
| N5 carry-over recertification | full relabel -> changed only | 73-78% fewer labels | real swaps | keep (cite DISCERN) |
| N5 fail-safe map | static -> fail-safe | mixed: one swap 3.3% -> 4.1% excess (both < eps) | real swaps | keep, report |
| D-101 traffic-mix drift monitor | off -> on | harsh drift: 6.8 -> 0.2 windows over eps (5 seeds), 0 labels, 0 false alarms in 4/5 seeds | mock stream | keep |
| D-102 N6 transfer + headroom H | H=0 -> H=0.01 | $0.98 -> $1.19/1k, 91.0% -> 91.5%, silent failures 6.3% -> 5.2%; mock H=0.02 absorbs E2/E3/E6 with 0 labels | real + mock | keep (profile option) |
| D-106 answer certificates + recall + DAG | off -> on | swap-caused wrong answers caught and corrected 100% (t1a/t1b: 3/3, 0 left); 79 instead of 200 recalls for t2a swaps (60% fewer); $0.35-0.75 per event | real swaps, 3,000-query stream | keep |
| D-100 injection pre-filter + security note | off -> on | live injected MCQ: wrong "A" -> correct "B"; 0/3,005 benchmark false flags | live + real | keep |
| D-103 N7 value-weighted delta | equal -> weighted | $0.975 -> $0.993/1k, 0 -> 1 exceedance | real | CUT |
| D-104 N8 recertification scheduler | fixed -> priority order | cost 1.32x -> 1.31x, labels equal | mock | CUT |
| N2 session hysteresis, N4 certified brevity | - | not measured on real models | - | unproven |

## Frozen test split (2026-10-20, D-114)
Main world (MotAPI ladder), code + math families, eps 0.05, delta 0.1, policy frozen before the test was opened.
| Method | n | accuracy | excess vs strong | $/1k q |
|---|---|---|---|---|
| Strong-only (A) | 220 | 94.5% | 0.0% | 8.68 |
| D-lite | 220 | 90.0% | 4.5% | 5.69 |
| N1 (certified) | 220 | 94.1% | 1.4% | 2.16 |
naive and global-beta: N/A (their ladders use t2a, which has no test labels). Caveat: the 220 items are those t1a answered before the real model swap of D-112 (not a random subset of 473). Report file: runs/n1_test_report.md.

## Real provider model swap (2026-10-20, D-112..D-115)
MotAPI silently served deepseek-v4.1-flash for t1a's configured deepseek-v4-flash. The live detector (served identity, D-113) revoked 7 of 10 cells (3 t1a; 3 t1b and 1 t2a via verifiers that call t1a); 3 t3a fail-safe cells kept.
| Serving (validation, n=366) | excess vs strong | $/1k q |
|---|---|---|
| before swap | 2.46% | 0.98 |
| static certificate after swap | 0.55% | 1.35 |
| N5 fail-safe | 0.00% | 4.65 |
| N5 + carry-over recert (all 3 families re-certified) | 0.82% | 1.33 |
Recertification labels: 157 (changed answers) vs 924 (full) = 83% fewer. N6 transfer: no family kept (negative). The swap was a mild upgrade (t1a 89.8% -> 91.6% on calibration), so the static certificate stayed valid here; N5's fail-safe cost 4.7x until recertification.
Frozen test (code+math; after the swap all 473 items, before it the 220 t1a answered first; report runs/swap_study/real_swap_test.md):
| Serving (test) | n | excess vs strong | $/1k q |
|---|---|---|---|
| before swap | 220 | 1.36% | 2.16 |
| static certificate after swap | 473 | 1.06% | 2.57 |
| N5 fail-safe | 473 | 0.00% | 12.16 |
| N5 + carry-over recert | 473 | 1.06% | 2.39 |
"before swap" reproduces the frozen-test N1 row (D-114), a consistency check.

## Second provider (x2, xKiro ladder) and its frozen test (2026-10-20, D-116)
| Split | Method | n | accuracy | excess vs strong | $/1k q |
|---|---|---|---|---|---|
| validation | strong-only | 373 | 90.1% | 0.0% | 1.27 |
| validation | N1 | 373 | 89.8% | 1.6% | 0.51 |
| test | strong-only | 753 | 90.4% | 0.0% | 1.44 |
| test | N1 | 753 | 90.6% | 1.5% | 0.56 |
Validity, 20 re-splits: N1 1 raw / 0 significant; global-beta 15 / 0; D-lite 5 / 0. Negative: one-tier-up fail-safe did not fix the t1b<-t1a replayed swap (6.4%); recertification did (1.1%). Reports: runs/x2/n1_report.md, n1_test_report.md, n5_real_report.md, pareto_report.md.

## Hard suite, provider B (2026-11-04, D-131)
World hard_B (xKiro ladder, T1 -> T3: t2a was never labelled), free verifiers only (vis-tests, arith,
agree-t1a/b, composites; the LLM judge was 28% complete and is left out), no tie-break voter. Calibration
807 items, validation n = 327, eps 5%, delta 10%; the hard frozen test split is NOT opened. Reports:
`runs/paper/v3_hard/` (local; default + symmetric).

Per-tier accuracy, validation: Omni-MATH t1a 14.4% / t1b 43.3% / t3a 42.2%; OlympiadBench 44.8 / 93.1 / 86.2;
SuperGPQA 19.2 / 50.0 / 50.0; CodeContests 18.4 / 75.5 / 63.3. Cost per 1k: t1a $1.38, t1b $0.37, t3a $8.81.
t1b-only is MORE accurate on average (59.6% vs 56.3%) but has 6.1% excess over t3a on validation and 7.4% on
calibration (above 5% in every family on calibration): the two models fail on different questions.

| Method (validation n = 327) | Accuracy | Excess | $/1k | Re-splits raw (significant) |
|---|---|---|---|---|
| Strong-only (t3a) | 56.3% | 0.0% | 8.81 | 0 (0) |
| t1b-only = RouteLLM (collapsed) | 59.6% | 6.1% | 0.37 | no certificate |
| D-lite | 53.2% | 3.1% | 8.69 | 4 (0) |
| Global-beta (pooled) | 54.7% | 4.6% | 8.06 | 16 (4) |
| CRC | 52.0% | 4.3% | 8.56 | 17 (5) |
| RACER-style | 57.5% | 1.8% | 5.51 | 7 (0) |
| **N1 (D-085 pruning)** | **54.1%** | **2.1%** | **8.54** | **2 (0)** |
| D-lite, symmetric pruning (post hoc) | 59.6% | 2.8% | 4.55 | 9 (0) |
| N1, symmetric pruning (post hoc) | 60.9% | 1.5% | 5.14 | 8 (0) |
| CRC, symmetric pruning (post hoc) | 59.9% | 3.7% | 3.39 | 16 (2) |

- All 3 families CERTIFIED (code route-only n=113 p=0.003; factual route-only n=330 p=0.031; math
  verify+escalate n=364 p=1e-5). Validity: N1 2/20 raw, 0 significant; pooled and CRC significant violations.
- NEGATIVE: N1 saved only 3% (cost 0.97 of strong-only); RACER-style saved 37% with a valid certificate.
  Cause: executor order by list price is [t1b, t1a, t3a]; D-085 prunes a rung only if a LATER rung dominates;
  t1a is dominated by the EARLIER t1b, so the middle band went to the weakest model.
- Post hoc ablation (flag CASCADE_PRUNE_SYMMETRIC=1, decided on TRAIN, introduced after seeing these
  validation results): N1 60.9% at $5.14 (0.58 of strong-only), 0 significant violations. It would also
  change the main-suite ladders (both providers), so it is NOT the default; confirm on the hard frozen test.
- Verifier blind spot by generator (audit, factual): agree-t1b accepts 39% of t3a's wrong answers vs 15% of
  t1a's. LLM judge (cohere/command-a) on 2,190 hard answers: passes 95% of right and 78% of wrong answers.
