# 15 — Decision Log

Format: ID · date · decision · why · status (ACCEPTED / PROPOSED / SUPERSEDED). Newest at the bottom. Never delete entries; supersede them.

| ID | Date | Decision | Why | Status |
|---|---|---|---|---|
| D-001 | 2026-10-02 | Source doc 1 (the engineering spec) is the source of truth; source doc 2 (the "master blueprint") is background only | Doc 2 contains unmeasured claims and unverified citations ([23](23_ORIGINAL_SPECS.md)) | ACCEPTED |
| D-002 | 2026-10-02 | Process order: novelty → architecture → docs → development | Owner's request; the goal is patent + paper | ACCEPTED |
| D-003 | 2026-10-02 | Novelty set: N1–N4 main track; N5 added as the "ultra" secondary and then chosen as the **lead framing** (N1 and N2 as enablers) | The search showed the base idea is prior art; N5 rated strongest | ACCEPTED (owner: "yes") |
| D-004 | 2026-10-02 | No API budget cap; the ledger, dry-run estimates, and approval before long jobs stay mandatory | Owner decision; net cost is the thesis | ACCEPTED |
| D-005 | 2026-10-02 | Deliverables: pip package, OpenAI-compatible endpoint, MCP server, local gold/black/gray animated UI | Owner request | ACCEPTED |
| D-006 | 2026-10-02 | Calibration uses LTT + exact binomial (Clopper–Pearson), not Hoeffding | About 8× fewer labels at the same power (computed, see [08](08_MATH_AND_CALIBRATION.md) §3) | ACCEPTED |
| D-007 | 2026-10-02 | Break-even split into S3a (before the estimator) and S3b (after) | A gate after the estimator cannot save the estimator's cost | ACCEPTED |
| D-008 | 2026-10-02 | Reuse over rebuild (about 70% pulled); own code focuses on N1–N5 and calibration | Owner request; speed matters (scoop risk) | ACCEPTED |
| D-009 | 2026-10-02 | Model-written code runs in a minimal isolated runner (subprocess + timeout + temp dir + resource limits). The owner said a sandbox isn't required; this is the minimum safe default | Code verifiers execute untrusted model output on the owner's machine | PROPOSED |
| D-010 | 2026-10-02 | The repo stays private; no public disclosure (GitHub, arXiv, demo video) before attorney review | Own disclosure can destroy patent novelty | ACCEPTED |
| D-011 | 2026-10-02 | Use a Python 3.11 or 3.12 venv instead of system 3.13 | ML wheel compatibility | SUPERSEDED by D-020 |
| D-012 | 2026-10-02 | UI = React + Vite + Tailwind + Framer Motion served locally by FastAPI; Tauri/PWA/APK as later wrappers | One web build serves all targets | PROPOSED |
| D-013 | 2026-10-02 | Headline guarantee is G-rel (excess error vs strong-only ≤ ε); G-abs also reported; LOW-ASSURANCE/abstain allowed | An absolute ε below the strong model's own error is infeasible | PROPOSED |
| D-014 | 2026-10-02 | Add harder datasets (MATH-500, MMLU-Pro, EvalPlus, LiveCodeBench) alongside GSM8K/HumanEval | Saturated benchmarks inflate savings | PROPOSED |
| D-015 | 2026-10-02 | The certificate end-to-end is computed empirically on the full pipeline (no generator–verifier independence assumption); β is used for pairing, thresholds, and audits | Differentiates N1 from PriceCheck; correct under correlation | ACCEPTED |
| D-016 | 2026-10-02 | The cell (task, executor, verifier, band[, L][, session]) is the shared unit of N1–N5; the registry skeleton ships in P0/P2 | Makes N5 possible later without refactoring | ACCEPTED |
| D-017 | 2026-10-02 | Default UX is "verify-then-stream"; "live-draft" optional and off by default | Cascades must verify before delivering | PROPOSED |
| D-018 | 2026-10-02 | Causal DAG blast-radius invalidation (doc 2) deferred; workspace uses trust levels + provenance | Scope; add it only if failure mining shows reuse errors | ACCEPTED |
| D-019 | 2026-10-02 | Package name `certcascade` (distribution + import); CLI command `cascade`; product name stays CASCADE | `cascade-orchestrator` and other variants are taken on PyPI; "certified cascade" matches N5 | ACCEPTED |
| D-020 | 2026-10-02 | Python 3.13 venv (`.venv`) | The 3.12 install on the laptop is broken; 3.13 is supported by our dependencies; owner delegated the choice | ACCEPTED |
| D-021 | 2026-10-02 | Git remote = private github.com/VarshithRao101/cascade; `scripts/autosync.py` commits and pushes every change, but **only while the repo is private** and never secret-like paths | Owner request (automation, token savings); protects patent novelty | ACCEPTED |
| D-022 | 2026-10-02 | Workflow: each phase is split into parts; each part is tested when built; an end-of-phase check runs everything; then **wait for the owner's "next"** before starting the next phase | Owner request | ACCEPTED |
| D-023 | 2026-10-02 | Baseline B = RouteLLM BERTRouter (`routellm/bert_gpt4_augmented`) run locally; `mf` added only if the provider serves OpenAI-compatible embeddings | `mf` needs OpenAI embeddings; BERT is an official RouteLLM router that needs no key | ACCEPTED |
| D-024 | 2026-10-02 | Items whose own gold solution fails our grader are excluded at load time (`data/EXCLUSIONS.json`, 3 items); splits stay frozen | Avoids label noise (A2) without re-splitting | ACCEPTED |
| D-025 | 2026-10-02 | Single-model baselines and router baselines are computed by replaying the label matrix (same prompts and answers); router τ tuned on calibration, reported on validation; test only at the end | Exact for A/A0; avoids paying twice; keeps test frozen | ACCEPTED |
| D-026 | 2026-10-02 | Math grading uses HF Math-Verify (Apache-2.0) with its internal timeouts off and our own 5 s thread timeout | Its default timeout spawns processes, which breaks on Windows | ACCEPTED |
| D-027 | 2026-10-02 | CPU-only torch on the laptop (RouteLLM router); CUDA torch only on the lab GPU (P8) | Laptop GPU is 4 GB; avoids a multi-GB CUDA install | ACCEPTED |
| D-012 | 2026-10-02 | (update) UI stack confirmed: React 19 + Vite 8 + Tailwind 4 + Motion 13, built into the package and served at `/` | Owner approved Node.js | ACCEPTED |
| D-028 | 2026-10-02 | Mock executors use a SYNTHETIC, learnable latent difficulty (source style, MATH level, length, digits, seeded noise) | Without it P2 could not be tested offline; mock numbers are never research results | ACCEPTED |
| D-029 | 2026-10-02 | P2 certificate semantics: the guarantee is per task FAMILY (whole policy); cells inherit the family state and keep their own n/k as evidence; fail-safe target = the strongest executor's cell (excess 0 under G-rel). Per-cell certificates come with N1/N5 | Per-cell tests need far more labels than the splits hold (~290 per cell) | ACCEPTED |
| D-030 | 2026-10-02 | Margin rule ON by default | Mock ablation: ON had 0 significant violations and −14% cost; OFF had 1 significant violation and −9% | ACCEPTED (re-check on real labels) |
| D-031 | 2026-10-02 | Re-split validity reports both raw exceedances and significant violations (held-out Clopper–Pearson LCB > ε) | Raw exceedance on small halves is noise-dominated; the guarantee is about population risk | ACCEPTED |
| D-032 | 2026-10-02 | Estimator = BGE-small (MIT) embeddings + handcrafted features + bootstrap ridge ensemble + logistic task head; loaded from the local cache, warmed up at server start | 19 ms warm on CPU; meets docs' order of magnitude (15 ms target) | ACCEPTED |
| D-033 | 2026-10-02 | N4 length class is decided BEFORE generation (style instruction + max_tokens cap); the guard continues anything that hits the cap | Length must shape the generation; a cap must never cut an answer (spec §8) | ACCEPTED |
| D-034 | 2026-10-02 | N4 loss = excess omission vs the same executor's L3 answer; one offset per family, fixed order +3…−2, fixed-sequence LTT; combined guarantee by union bound (ε + ε_len, δ + δ_len) | Sample-efficient (one parameter per family); valid without independence assumptions | ACCEPTED |
| D-035 | 2026-10-02 | Length head = per-class correctness models; predicted class = shortest with P(correct) within 0.03 of L3 | The "shortest class that happened to be correct" target is biased short by single-draw luck (measured: offsets +2/+3 vs 0) | ACCEPTED |
| D-036 | 2026-10-02 | Exhausted truncation guard → assurance "low"; continuation stitching drops repeated tails ≥ 12 chars | Never present a cut-off answer as certified | ACCEPTED |
| D-037 | 2026-10-02 | Open-ended completeness uses a question-aware lexical fact matcher by default; an LLM fact judge plugs into the same protocol once a key exists | Offline, conservative (under-counts paraphrases) | ACCEPTED |
