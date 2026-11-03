# 19 — Open Questions

When answered, write the answer here with the date and add a decision in [15](15_DECISIONS.md).

## Blocking P0
| ID | Question | Proposed default | Status |
|---|---|---|---|
| Q1 | OK to `git init` this folder? | Yes; remote = private repo github.com/VarshithRao101/cascade, auto-synced by scripts/autosync.py (push only while private) | ANSWERED 2026-10-02 |
| Q2 | Python version for the venv | 3.13 (the 3.12 install on the laptop is broken; Store Python 3.13.13 works) | ANSWERED 2026-10-02 (owner: "your wish") |
| Q3 | Distribution name on PyPI | `certcascade` (free on PyPI 2026-10-02; `cascade`, `cascade-orchestrator`, `cascade-llm`, `cascade-ai`, `llm-cascade` are taken). Import `certcascade`, CLI `cascade` | ANSWERED 2026-10-02 |

## Blocking P1
| ID | Question | Proposed default | Status |
|---|---|---|---|
| Q4 | Aggregator details | motapis.com/v1 (OpenAI-compatible, new-api gateway); 17 models; public list prices at /api/pricing; key in `.env` | ANSWERED 2026-10-02 |
| Q5 | Which models for tiers? | D-038: t1a deepseek-v4-flash, t1b minimax-m3, t2a grok-4.6, t3a gpt-6-astra; judge claude-sonnet-5-5 | PROPOSED 2026-10-02 (owner to confirm) |
| Q6 | Laptop T1 model for development (4 GB VRAM) | A 1–3B instruct model at 4-bit through Ollama | OPEN |
| Q7 | Guarantee type: G-rel (vs strong-only) as headline? Abstain / LOW-ASSURANCE allowed? | G-rel headline, G-abs reported, LOW-ASSURANCE allowed (D-013) | OPEN |
| Q8 | ε/δ defaults per task type, or measure first? | Measure first; start ε=0.05, δ=0.1 for the experiments | OPEN |
| Q9 | Add harder datasets (D-014)? | Yes | ANSWERED 2026-10-25: hard suite frozen (D-120) |

## Later
| ID | Question | Status |
|---|---|---|
| Q10 | Lab GPU: model(s), VRAM, RAM, OS, admin rights, Docker, internet access, allowed run times | OPEN |
| Q11 | Wall power meter available in the lab? | OPEN |
| Q12 | UI tech OK (D-012)? Desktop wrapper (Tauri) wanted? Android APK still wanted? | OPEN |
| Q13 | Who labels open-ended audits: strong-model reference, the owner, or classmates? | OPEN |
| Q14 | Is there an academic advisor / co-author? (affects authorship, lab access, venue) | OPEN |
| Q15 | Target venue and deadline preference | OPEN |
| Q16 | Patent attorney: timing and jurisdiction preference | OPEN |
| Q17 | Isolation for code verifiers (D-009): OK with the subprocess runner on Windows, or install WSL2? | OPEN |
| Q18 | Electricity price and GPU amortization assumptions for the cost model | OPEN |

## Added in P4 (2026-10-02)
| # | Question | Proposal | Status |
|---|---|---|---|
| Q19 | Approve real label collection on motapis? Pilot (`cascade labels --limit 20 --approve 9887b389`, 1,572 calls, ~$2.60 list) then full (`--approve 5313727b`, 12,020 calls, ~$16.52 list); the key appears to be free-group | Run pilot first, check accuracy and failure modes, then full | ANSWERED 2026-10-03: approved; 11,750 labels final (D-096) |
| Q20 | Judge verifier labels (claude-sonnet-5-5) are extra paid calls (one per labeled answer); `cascade verify-labels --dry-run` prints the estimate and code after real labels exist | Run after the full label matrix | PARTLY: hard_B judge plan 61eba569 approved 2026-11-01 (D-124); 2,190 / 7,785 done, paused (D-127) |
| Q21 | Retrieval verifier for factual items needs a corpus (e.g. Wikipedia dump) | Defer to P5+; factual items use agreement/judge | OPEN |

## Added in P5 (2026-10-02)
| # | Question | Proposal | Status |
|---|---|---|---|
| Q22 | Multi-turn data for N2: pull CoQA + Multi-IF and measure the switch matrix (drift per executor pair) on real models (paid; needs its own dry run) | After the single-turn label matrix | ANSWERED 2026-11-03: CoQA switch matrix on provider B (D-126) |
| Q23 | Separate `artifacts_dir` for the mock world (`runs/mockcheck/artifacts`) so real calibration never mixes with mock artifacts | Yes, before the first real `cascade calibrate` | OPEN |
| Q24 | Value of latency for the break-even gate (`policy.latency_value_per_s`, $ per second of delay) | 0 until the owner sets it | OPEN |

## Added in P6 (2026-10-03)
| # | Question | Proposal | Status |
|---|---|---|---|
| Q25 | Probe schedule and budget on motapis (16 canaries x 4 executors per probe; how often?) | Hourly while serving, plus before every calibration; dry-run estimate first | OPEN |
| Q26 | Scoop re-check (arXiv: certificate / recertification / model update + routing) before submission | Done 2026-10-03 (docs/04 addendum: no scoop; GhostPrint threat noted); repeat before submission | PARTLY ANSWERED |
| Q27 | A real model-update event for E1/E6: two versions of the same model on the aggregator (or a local Q4 vs Q8 pair on the lab GPU, E2) | Pick after the label matrix exists | ANSWERED 2026-10-20: real MotAPI swap deepseek-v4-flash -> v4.1 (D-112..D-115) |

## Added in P7 (2026-10-03)
| # | Question | Proposal | Status |
|---|---|---|---|
| Q28 | Register CASCADE in the owner's Claude Code / Antigravity (changes the owner's tool config) | Owner runs the snippet from Settings; then the live demo (U3) is recorded | OPEN |
| Q23 | (P5) Separate artifacts for the mock world | Done: D-061 | ANSWERED |
