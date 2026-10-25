# 04 — Prior Art Register

Search date: 2026-10-02, about 40 web queries across arXiv, ACL Anthology, GitHub, Google Patents, and tech blogs.
"Depth" records how closely each item was read: **A** = abstract or summary only, **P** = paper body partially read, **R** = repo README read.
**This is not a professional patent search.** A patent attorney must run a formal search with claim analysis before filing ([17](17_IP_AND_PUBLICATION.md)).

## 1. Routing and difficulty scoring
| Work | Link | Depth | What it does | What it lacks vs CASCADE |
|---|---|---|---|---|
| RouteLLM (2024) | https://arxiv.org/abs/2406.18665 · https://github.com/lm-sys/RouteLLM | A | Learned router between 2 LLMs; threshold on router score | Two models only; no certificate; no verifiers. **Baseline B** |
| RouteNLP (2026-04) | https://arxiv.org/abs/2604.23577 | P | DistilBERT multi-task head predicts difficulty + minimum tier; 4 tiers; CRC thresholds (500 calibration examples, 5%); clusters failures → distillation loop | No verifiers; no multi-turn; no length control; violations up to 8.1% under shift; calibrate-once |
| IRT-Router (2025) | https://arxiv.org/abs/2506.01048 | A | Item-response theory: model ability × query difficulty | No guarantee |
| VDAR-Router (2026-07) | https://arxiv.org/abs/2607.18098 | A | Verbalized difficulty analysis + retrieval | No guarantee |
| BEST-Route | (cited in survey) | A | Multi-head DeBERTa router; choice of model and sampling | No guarantee |
| LLMRouterBench (2026-01) | https://arxiv.org/abs/2601.07206 | A | Large benchmark (~206k query–model pairs) | Data source for us (see [14](14_REUSE_PLAN.md)) |
| Routing survey (2026-03) | https://arxiv.org/abs/2603.04445 | A | Survey of routing and cascading | Background |
| Register Bias in complexity routing (2026-09) | https://arxiv.org/abs/2609.17542 | A | Complexity routers are biased by register | Risk for our estimator ([16](16_RISKS_AND_ASSUMPTIONS.md)) |
| Unsolvability / co-failure ceiling (2026) | https://arxiv.org/abs/2605.07395 · https://arxiv.org/abs/2606.27288 | A | No router can beat the rate at which all models fail together | Bounds our achievable accuracy |

## 2. Cascades with guarantees (closest to N1/N3/N5)
| Work | Link | Depth | What it does | What it lacks |
|---|---|---|---|---|
| Conformal Cascade (2026-07) | https://arxiv.org/abs/2607.25018 | A | Prediction-set size as the deferral rule; 1−Kα coverage; 18 MC benchmarks | No verifier; MC only (open-ended left as future work); single turn; calibrate-once |
| Conformal LLM Routing, ACL SRW (2026) | https://aclanthology.org/2026.acl-srw.70.pdf | A | Conformal routing on model confidence | No verifier; single turn |
| BalanceRAG (2026-05) | https://arxiv.org/abs/2605.20084 | A | Joint threshold lattice over LLM-only + RAG; selective risk | 2 branches; no tiers/verifiers → N3 extends this |
| Calibrate-Then-Delegate (2026-04) | https://arxiv.org/abs/2604.14251 | A | LTT risk + budget guarantees for safety-monitor cascades | Safety monitoring, not answer routing |
| Edge-Cloud-Expert cascades (2025-12) | https://arxiv.org/abs/2512.20012 | A | LTT over multiple thresholds, human expert tier | Static; telecom domain |
| UCCI (2026-05) | https://arxiv.org/abs/2605.18796 | A | Isotonic-calibrated uncertainty, cost-optimal thresholds | NER only; no verifier |
| CR² (2026-05) | https://arxiv.org/abs/2605.12001 | A | Device–edge routing, CRC false-accept control, margin gate, energy/latency | Wireless edge; 2 levels |
| **PriceCheck (2026-09-27)** | https://arxiv.org/abs/2609.37493 | P | Selective answering; "prices" label-free checks (completeness, leak, cost); exact binomial + Bonferroni certification; cascaded checks | **Closest to N1.** Global leak (not conditioned on generator tier); no model routing; single turn; stages assumed conditionally independent; calibrate-once |
| Trust or Escalate (ICLR 2025) | https://arxiv.org/abs/2407.18370 | A | Cascaded LLM judges with a guarantee of agreement with humans | Judging, not answering |
| Conformal Arbitrage (2025) | https://arxiv.org/abs/2506.00911 | A | Risk-controlled delegation between models for competing objectives | Static |
| MultiRisk (2025-12) | https://arxiv.org/abs/2512.24587 | A | Multiple risks via iterative thresholding | Generic |

## 3. Verifiers and blind spots (N1)
| Work | Link | Depth | Key fact | Gap |
|---|---|---|---|---|
| **Cheap Verifiers, Large Blind Spots (2026-09)** | https://arxiv.org/abs/2609.01345 | P | Blind spot β rises 0.12→0.55 with student strength; dashboard shows flat 3% while true error is up to 32%; conservation law; self-improvement collapses | **No fix proposed** → motivates N1 + N5 |
| Partially Correlated Verifier Cascades (2026-07) | https://arxiv.org/abs/2607.13918 | A | Latent false-accept rate; concave log-odds; blind-spot ceiling; recommends decorrelation | Theory, no calibration procedure |
| Noisy but Valid (ICLR 2026) | https://arxiv.org/abs/2601.20913 | A | Certifies failure rate with imperfect judges via TPR/FPR from a small human set | Evaluation, not routing |
| Nine Judges, Two Effective Votes (2026-05) | https://arxiv.org/abs/2605.29800 | A | Correlated judges carry about 2 effective votes | Shows label-free panels are weak |
| Self-Consistency (Wang et al., 2022) | https://arxiv.org/abs/2203.11171 | A (checked 2026-10-07) | Majority vote over sampled reasoning paths of ONE model | Voting itself is prior art for N1c; no cascade, no guarantee |
| FrugalGPT (Chen et al., 2023) | https://arxiv.org/abs/2305.05176 | A (checked 2026-10-07) | LLM cascade with a learned answer scorer and per-tier thresholds | Cascade cost cutting; no certificate, no vote between cheap models |
| AutoMix (2023) | https://arxiv.org/abs/2310.12963 | A (checked 2026-10-07) | Self-verification + POMDP router decides escalation to a larger model | Escalation without a statistical guarantee; no cross-model vote |
| MoT cascades (ICLR 2024) | https://arxiv.org/abs/2310.03094 | A (2026-10-07) | Weak model's answer consistency over sampled CoT/PoT answers (vote / verify) decides escalation; ~40% of strong cost | **Voting/consistency-gated escalation is prior art.** Single weak model, thresholds tuned, no certificate |
| Semantic Agreement cascades (EMNLP 2025 Ind.) | https://arxiv.org/abs/2509.21837 | A (2026-10-07) | Meaning-level agreement of an ensemble of small models gates deferral; training-free; 40% cost | **Cross-model agreement as the deferral signal is prior art** (our `agree-*` check). No guarantee |
| CascadeDebate (2026-04) | https://arxiv.org/abs/2604.12262 | A (2026-10-07) | Lightweight agent ensembles deliberate at escalation boundaries and resolve uncertain cases by consensus BEFORE escalating | **Closest to N1c's mechanism** (cheap consensus before escalation). Online threshold optimizer; no statistical guarantee; no revocation |
| LLMs as a Jury (2026-07) | https://arxiv.org/abs/2607.10139 | A (2026-10-07) | Cross-model consensus panel selects answers; agreement-gated 2-model -> 4-model panel; closed-form law predicts consensus accuracy | Panel consensus prior art; prediction law, not a calibrated risk certificate; no model-change handling |
| **DISCERN / Pay Only for Disagreement (2026-07)** | https://arxiv.org/abs/2609.17560 | A (2026-10-16) | Certified no-regression verdict for ONE model update: risk difference bounded by the unlabeled disagreement rate (zero-label tier) + anytime-valid labelling of sampled disagreements | **Close to N5 carry-over recertification** (label only what changed). No routing, no per-cell certificates, no revocation, no fail-safe, no verifier path, no drift. N5 must cite it and claim the per-cell lattice, not "label only disagreements" |
| Cheap Verifiers, Large Blind Spots (2026-09) | https://arxiv.org/abs/2609.01345 | A (2026-10-16) | Measures blind spots of cheap-verifier cascades; argues for audits independent of the verifier | **Weakens N1's novelty** (per-tier blind-spot audit is now discussed); no certificate, no pairing choice |
| Partially Correlated Verifier Cascades (2026-07) | https://arxiv.org/abs/2607.13918 | A (2026-10-16) | Correlated verifier errors cap cascade reliability; recommends decorrelation | Theory/measurement; no certified pairing or revocation |
| RACER (2026-03) | https://arxiv.org/abs/2603.06616 | A (2026-10-16) | Conformal risk control layered on existing LLM routers | Calibrate-once; no revocation |
| RouteGuard (2026-08) | https://arxiv.org/abs/2608.07583 | A (2026-10-16) | Certifies routing gain in multi-agent systems, in-workload only | Withholds the certificate across workloads but no automatic revocation/recert |
| Policy-bounded, provenance-aware deployment assurance for LLM routing (SSRN 7554440, 2026) | https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7554440 | TO CHECK (page blocked) | Versioned router package as assurance unit; update reuses unaffected decisions, reruns affected ones | **Possibly close to N5 localized replay**; states it does NOT certify production behaviour. Attorney must read the full text |
| IRIS / One Token Is Enough / AgentProv (2026) | https://arxiv.org/abs/2607.20860 · https://arxiv.org/abs/2607.10252 · https://arxiv.org/abs/2609.00052 | A (2026-10-16) | Black-box detection of silent model substitution in gateways | **Prior art for our swap probes**; ours only claims coupling to certificate revocation |
| vCache (ICLR 2026) | https://arxiv.org/abs/2502.03771 | A (2026-10-16) | Semantic cache with a user-set error bound | Prior art for certified answer reuse |
| AEX: attestation and provenance for LLM APIs (2026-03) | https://arxiv.org/abs/2603.14283 | A (2026-10-16) | Signed attestation binding request and output commitments | Proves who produced what, explicitly NOT correctness; no statistical bound, no revocation, no recall. Prior art for the SIGNING part of D-106 only |
| Proof-Carrying Certificates for LLM Pipelines (2026-05) | https://arxiv.org/abs/2605.16407 | A (2026-10-16) | Per-response assurance card with Lean-checked formal certificates; compositional stability budget | Formal stability, no statistical error bound, no revocation, no recall of past answers |
| Authorization Closure Graph (2026-09) | https://arxiv.org/abs/2609.32428 | A (2026-10-16) | Versioned state; invalidates only downstream nodes when an input changes (authorization domain) | Prior art for DAG invalidation as a pattern; not reliability certificates, no statistical guarantee, no recall |
| Evidence-Bound Gateway-Path Provenance (2026-06) | https://arxiv.org/abs/2606.22560 | A (2026-10-16) | Enclave gateway signs routing evidence | Integrity of routing, not answer correctness |
| judgepanel (tool) | https://github.com/mohammadi-hadi/judgepanel | A | Dawid–Skene judge accuracy without gold labels | Assumes conditional independence |
| darrshangovender/cascade (repo, MIT) | https://github.com/darrshangovender/cascade | R | Verifier-gated 3-tier cascade; Rule/SelfCheck/Consistency/Judge verifiers; offline grid threshold optimizer; mock-only results | No guarantee, no multi-turn, no length control, no reuse. **Reference implementation for verifiers** |
| C3PO (2025-11) | https://arxiv.org/abs/2511.07396 | A | Optimized cascades | — |

## 4. Multi-turn, switching, caching (N2)
| Work | Link | Depth | Key fact | Gap |
|---|---|---|---|---|
| MTRouter (ACL 2026) | https://arxiv.org/abs/2604.23530 · https://github.com/ZhangYiqun018/MTRouter | A | History–model joint embeddings; fewer switches; cost-aware | No guarantee. **Baseline for N2** |
| Sequential multi-turn routing (2026-04) | https://arxiv.org/abs/2604.12385 | A | Long-horizon routing; cache-aware cost | No guarantee |
| Switch-matrix drift (ICLR 2026 workshop) | https://arxiv.org/abs/2603.03111 | A | One handoff swings results −8 to +13 pts; drift decomposed into prefix influence + suffix susceptibility (~70% of variance) | Measurement only → we use the method to calibrate γ |
| The Handoff Tax (2026-08) | https://arxiv.org/abs/2608.24358 | A | Escalating with the full trajectory recovers less than half the gap | No guarantee |
| SWRouter (2026-09) | https://arxiv.org/abs/2609.11414 | A | Similarity-contractive window routing for multi-turn | Check overlap before P5 |
| Cache-aware routing (blogs) | https://blog.dailydoseofds.com/p/llm-routing-can-cost-more-than-not | A | Switching breaks prefix cache; session pinning | Heuristic |

## 5. Length and brevity (N4)
| Work | Link | Depth | Key fact | Gap |
|---|---|---|---|---|
| R2-Router (ICML 2026) | https://arxiv.org/abs/2602.02823 · https://github.com/UCF-ML-Research/R2-Router | A | Jointly selects LLM + output-length budget; 4–5× lower cost | No risk guarantee. **Baseline for N4** |
| Token-budget-aware routing (2026-04) | https://arxiv.org/abs/2604.09613 | A | Routes on total token budget | Serving-level |
| Chain of Draft, TALE | (spec doc 1) | — | Brevity in reasoning | No certificate |

## 6. Drift, monitoring, change, anytime-valid (N5 neighbors)
| Work | Link | Depth | Key fact | Gap vs N5 |
|---|---|---|---|---|
| **DRS: Drift-Aware LLM Routing (2026-09)** | https://arxiv.org/abs/2609.00662 | A | Handles request-mix and model-frontier drift; shadow-audit stream; sliding window | **Regret** bounds, not a risk certificate; forgets old evidence; no carry-over; no fail-safe |
| Anytime-Valid CRC (Hultberg, 2026-02) | https://arxiv.org/abs/2602.04364 | A | CRC valid at all times over a growing calibration set | A tool we use; no routing or model swaps |
| Conformal Selective Acting (2026-05) | https://arxiv.org/abs/2605.20270 | A | e-process per threshold; anytime selective risk | RLVR setting |
| Who Drifted? (2026-06) | https://arxiv.org/abs/2606.15474 | A | Anytime-valid attribution of system vs judge drift | Evaluation pipelines |
| Adaptive auditing (2026-05) | https://arxiv.org/abs/2605.07002 | A | Testing by betting for audits | Generic |
| No Universal Signal (2026-08) | https://arxiv.org/abs/2608.13607 | A | Sample-level regressions on version updates aren't predictable by any single signal; selective fallback to the old model | No certificate; no label carry-over |
| MUSCLE (2024), Positive-Congruent Training (2020) | https://arxiv.org/abs/2407.09435 · https://arxiv.org/abs/2011.09161 | A | Negative flips on model updates | Training-side |
| prompt-replay (tool/blog) | https://dev.to/mukundakatta/prompt-replay-record-and-replay-llm-prompts-across-models-3gld | A | Record/replay/diff prompts across model versions | No statistical guarantee |
| Routing Should Pay for Itself (2026-09) | https://arxiv.org/abs/2609.37402 | A | Supervision-amortized break-even (SA-BEP) | Not per-query; no certificate |
| Is Escalation Worth It? (2026-05) | https://arxiv.org/abs/2605.06350 | A | Cascades pay the cheap model before deciding; pre-generation routers often win | Motivates our router-first + verify design |
| Learning to Route from Bandit Feedback (BaRP) | https://arxiv.org/abs/2510.07429 | A | Partial-feedback routing | No guarantee |
| Route Receipts (2026-05) | https://arxiv.org/abs/2605.01710 | A | Per-answer routing transparency record | No statistics; our certificate could be emitted as a receipt |
| Proof-Carrying Certificates for LLM Pipelines (2026-05) | https://arxiv.org/abs/2605.16407 | — (not reviewed) | Trust-boundary architecture | **Must review before P6** |

## 7. Agents and trajectory risk (adjacent)
| Work | Link | Depth | Note |
|---|---|---|---|
| Role-Stratified CRC for tool calls (2026-07) | https://arxiv.org/abs/2607.24343 | A | Per-role risk budgets |
| Post-hoc trajectory-risk certification (2026-08) | https://arxiv.org/abs/2608.05199 | A | Agent trajectories |
| ToolChain-CRC (2026-06) | https://arxiv.org/abs/2606.18467 | A | CRC under tool drift; check before P6 |

## 8. Energy-aware routing
| Work | Link | Depth | Note |
|---|---|---|---|
| GreenServ (2026-01) | https://arxiv.org/abs/2601.17551 | A | Energy-efficient context-aware routing |
| CR² | above | A | Energy in device–edge routing |

## 9. Products and open-source proxies (no novelty, but competitors)
| Name | Link | Note |
|---|---|---|
| NadirClaw | https://github.com/winnyschuster/NadirClaw | Cheap/premium router; OpenAI-compatible; works with Claude Code |
| Sycatle/llm-router | https://github.com/Sycatle/llm-router | Classifier + deterministic tier policy behind one endpoint |
| OmniRoute | https://hoangyell.com/omniroute-explained/ | 290+ providers; MCP server; fallback on 429 |
| Not Diamond, Martian, OpenRouter auto | vendor sites | Commercial routers |

## 10. Patents (shallow scan only)
| Item | Link | Note |
|---|---|---|
| US20250165752A1 | https://patents.google.com/patent/US20250165752A1/en | Matching query capabilities to LLMs by cost scores |
| US12524508 | (USPTO) | Resource-sensitive model selection and output validation |
| US20250238616A1 | https://patents.google.com/patent/US20250238616A1/en | Token optimization in LLM interactions |
No patent found on revocable per-cell risk certificates with label carry-over. This is **unverified**; the attorney must search.

## Re-check protocol
Before P4 (N1), P5 (N2), P6 (N5), and before submission, re-run searches for:
"risk certificate" routing; "recertification" LLM; "model update" conformal; "verifier" "blind spot" guarantee; "hysteresis" routing; "length" risk control LLM.
Log the date and new hits below.

### Search log
- 2026-10-02: initial searches (session 1). Found PriceCheck (closest to N1) and DRS (closest to N5).

## Scoop re-check 2026-10-03 (Q26, during P7/real-data start)
Searches: arXiv/web for certificate / recertification / model update / revocation + LLM routing; patents for "risk certificate" + router + fallback + fingerprint.
| Work | Link | Relation | Overlap with CASCADE |
|---|---|---|---|
| RACER: risk-aware calibrated efficient routing (2026-03) | https://arxiv.org/abs/2603.06616 | A | Distribution-free risk control for routing with nested model sets and abstention; calibrate-once, no change detection, revocation, fail-safe or carry-over (abstract). Cite as a static baseline next to RouteNLP |
| When can CRC certify LLM outputs? (2026-06) | https://arxiv.org/abs/2606.29054 | B | Limits of CRC for structured outputs; no routing/changes |
| GhostPrint: fingerprint spoofing in LLM inference services (2026-06) | https://arxiv.org/abs/2606.16100 | **Threat** | Malicious providers can fine-tune a weaker model to evade user-side fingerprinting. Impact on N5: canary probes alone are not trustworthy against an adversarial provider -> keep exogenous audits + e-process as the backstop (already in the design), keep the canary set secret and rotate it; state the threat model in the paper and patent (detects honest/accidental substitution by probes; adversarial substitution only through audited risk) |
| Calibrate-Then-Delegate, Role-Stratified CRC | (already listed) | A | Mention recalibration after shift, but no localized revocation / fail-safe / label carry-over |
| Patent search (web) | - | - | No patent found combining per-cell risk certificates with dependency fingerprints, revocation, fail-safe rerouting and replay-based label carry-over (web search only; a professional search is still needed) |
Verdict: no direct scoop of N5 found. A professional prior-art search by the attorney remains necessary before filing.
