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
