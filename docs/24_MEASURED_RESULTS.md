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
