# 18 — Glossary

| Term | Meaning |
|---|---|
| **Executor** | Anything that can produce an answer: rules, SymPy solver, sandboxed Python, retrieval+model, local model, API model |
| **Tier (T0–T3)** | Capability/cost level of executors. T0 rules/solver, T1 local small ("normal"), T2 mid API ("medium"), T3 strong API ("hard") |
| **Sub-tier (T1a, T1b…)** | A model within a tier, chosen by finer calibrated cut points on the score (the owner's "decimal" idea) |
| **Score s** | Estimated difficulty in [0,10], continuous (e.g. 4.56) |
| **Uncertainty u** | Half-width of the score's uncertainty interval |
| **Band b** | The score interval between two consecutive cut points |
| **Cell** | (task type, executor, verifier, band[, length class][, session state]): the unit that holds a certificate |
| **Certificate** | A cell's statistical statement "delivered error ≤ ε with probability ≥ 1−δ", plus evidence and dependency fingerprints |
| **Cell states** | CERTIFIED (valid), PROVISIONAL (approximate evidence, e.g. open-ended carry-over), REVOKED (a dependency changed or an alarm fired), UNCERTIFIED (no evidence yet) |
| **ε (epsilon)** | Risk limit set by the operator |
| **δ (delta)** | Probability that the guarantee itself fails |
| **G-abs / G-rel** | Absolute selective risk / excess risk relative to the strong-only baseline |
| **Selective risk** | Error rate among delivered (non-abstained) answers |
| **LTT** | Learn-Then-Test: choose thresholds by multiple hypothesis testing so the guarantee survives the search |
| **Fixed-sequence testing** | Test thresholds in a pre-set order and stop at the first failure; controls family-wise error at δ |
| **Clopper–Pearson / exact binomial** | Exact confidence bound for an error rate from k errors in n trials |
| **Blind spot β** | P(verifier passes \| answer is wrong) |
| **False reject φ** | P(verifier fails \| answer is correct) |
| **Silent failure** | Wrong answer delivered with the verifier passing |
| **Margin rule** | If the score is within u of a boundary, go up one tier or force verification |
| **Break-even gate (S3a/S3b)** | Skip orchestration or verification when its overhead exceeds the expected savings |
| **Hysteresis (N2)** | Separate switch-up and switch-down boundaries with a gap γ, to avoid flip-flopping and handoff drift |
| **Switch matrix** | Measurement of accuracy when model m answers early turns and model m' answers later ones |
| **Handoff summary** | Compact conversation summary used when switching models |
| **Change event** | Anything that may invalidate certificates: a model/verifier/router/config change, an e-process alarm |
| **Fingerprint** | A hash of a component's behavior on canary prompts (plus version metadata), used to detect changes |
| **Epoch** | The time between change events for a cell |
| **Fail-safe routing** | Sending traffic from a revoked cell to the cheapest certified cell above it |
| **Replay** | Re-running stored calibration prompts on a changed component |
| **Carry-over** | Reusing old correctness labels for answers that are equivalent after the change |
| **Flip set** | Calibration items whose answers changed after a change event |
| **Audit** | An exogenous label (ground truth / strong reference / human) on a sampled live answer |
| **e-process** | A sequential test statistic valid at any stopping time; used to raise alarms |
| **Conservation law** ("Cheap Verifiers") | The finding that in-loop metrics can't reveal a cascade's true degradation |
| **Length class L0–L3** | Minimal / short passage / compact structured / detailed-but-optimized |
| **Truncation guard** | Continues generation when `finish_reason=length` instead of returning a cut-off answer |
| **Net cost** | Total cost including router, estimator, verifier, retries, escalations, history, cache loss, fail-safe, audits, energy |
| **Ledger** | Itemized record of every cost term (SQLite + JSONL) |
| **Stage A / B / C** | API experiments / lab-GPU local experiments / comparison and decision |
| **Setups A/B/C/D** | Strong-only / RouteLLM / router+concise / full CASCADE |
| **LOW-ASSURANCE** | Answer delivered without a valid certificate, explicitly tagged |
| **MCP** | Model Context Protocol: how agents like Claude Code call CASCADE as a tool |
