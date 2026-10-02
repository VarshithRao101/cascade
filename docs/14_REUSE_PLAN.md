# 14 — Reuse Plan (pull, don't rebuild)

The owner's goal is to pull about 70% of the plumbing from existing work (ESTIMATE). Our own code concentrates on N1–N5, calibration, the certificate lifecycle, and the glue.
**Licenses must be checked at the time of pull** and recorded in this table. Anything without a clear permissive license is reference-only until cleared.
The owner will contact authors personally. We also cite every source in the paper and keep a `THIRD_PARTY_NOTICES.md` in the repo.

| Component | Source | License (to confirm) | How we use it | Our changes |
|---|---|---|---|---|
| Multi-provider LLM calls | LiteLLM | MIT (believed) | All API and local calls, usage/token accounting | Wrapped in the `Executor` adapter; fingerprint probes |
| Local serving | Ollama, vLLM | MIT / Apache-2.0 (believed) | T1 (and lab T2) | None (external services) |
| Router baseline | RouteLLM (lm-sys) | Apache-2.0 (believed) | Baseline B (mf router) | Threshold calibration on our validation split |
| Multi-turn baseline | MTRouter (ZhangYiqun018) | verify | N2 baseline | Adapter to our tiers |
| Length baseline | R2-Router (UCF-ML-Research) | verify | N4 baseline | Adapter |
| Verifier reference | darrshangovender/cascade | MIT (README) | Ideas/patterns for Rule/SelfCheck/Consistency/Judge verifiers; B3 baseline | Reimplemented behind our `Verifier` interface |
| Check-pricing reference | PriceCheck code (GitHub, per paper) | verify | B4 baseline (global-leak certificate) | Adapter |
| Router labels | LLMRouterBench | verify | Extra estimator training data (where models overlap) | Mapping to our task types |
| Symbolic math | SymPy | BSD (believed) | Solver + math verifier | — |
| Code tests | EvalPlus (HumanEval+/MBPP+) | Apache-2.0 (believed) | Datasets + test harness | Run inside our isolated runner |
| Embeddings | sentence-transformers (e.g. bge-small / MiniLM) | Apache-2.0 (library); model licenses vary | Estimator features, retrieval | — |
| Vector store | Chroma or FAISS | Apache-2.0 / MIT (believed) | Retrieval executor | — |
| Classical ML | scikit-learn, LightGBM | BSD / MIT (believed) | Estimator heads, isotonic calibration | — |
| Bounds / e-processes | `confseq` (Waudby-Smith/Howard) if suitable, else our own | verify | Betting CIs, e-processes for N2/N5 | Our wrappers + tests vs synthetic truth |
| API server | FastAPI, uvicorn, sse-starlette | MIT/BSD (believed) | Endpoint + SSE | — |
| MCP | Official MCP Python SDK | MIT (believed) | MCP server | — |
| Energy | pynvml, CodeCarbon | BSD / MIT (believed) | NVML sampling; estimates | Idle subtraction, attribution |
| Data handling | pandas, HF `datasets` | BSD / Apache-2.0 | Eval | — |
| Plots | matplotlib | PSF-style | Reports | — |
| UI | React, Vite, Tailwind, Framer Motion, Recharts | MIT (believed) | Frontend | Our design system |

## What we build ourselves (the IP core)
- `calibration/`: LTT engine, exact-binomial cells, pooling, lattice ordering.
- `certificate/`: registry, dependency fingerprints, revocation, fail-safe, replay, equivalence, carry-over, audit allocation, e-process monitor, gated updates **(N5)**.
- `verifiers/audit_blindspot.py` + pairing + acceptance rule **(N1)**.
- `session/hysteresis.py`, switch matrix, handoff **(N2)**.
- `router/lattice.py` **(N3)**, `concise/length_policy.py` **(N4)**.
- Pipeline orchestration, ledger, trace events, UI design.

## IP note
Using open-source code under permissive licenses does not by itself block patenting **our** method. Apache-2.0 does include patent-grant and termination terms, so the attorney should review the dependency list ([17](17_IP_AND_PUBLICATION.md)).
