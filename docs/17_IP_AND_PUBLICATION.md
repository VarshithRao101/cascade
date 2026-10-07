# 17 — IP and Publication Strategy

> **Not legal advice.** Claude is not a patent attorney. Everything here is a plan to discuss with a qualified patent attorney, who decides the filing strategy, jurisdictions, and claim language.

## 1. Disclosure rules (effective now)
- **No public disclosure** before the attorney says so. That means no public GitHub repo, arXiv preprint, conference submission, blog, social post, public demo video, or open talk.
- Grace periods differ by country. Some allow a limited grace period for the inventor's own disclosure, while many require absolute novelty at the filing date. Assume the strictest case until the attorney advises otherwise.
- Share details only with people who need them (advisor, attorney). Ask the attorney whether NDAs are needed.
- Keep **dated records**: git commits (local, private), these docs, experiment logs. They help document conception and reduction to practice.

## 2. Sequence (proposed)
1. **Now:** private repo; docs dated 2026-10-02 record the conception of N1–N5.
2. **After P6 (N5 working + first E1–E6 results):** write the invention disclosure (template in §4) and meet the attorney.
3. **Attorney decision:** for example, a provisional application first. Then paper submission/preprint only after filing.
4. **P9:** paper submission; non-provisional/PCT decisions per the attorney's timeline.
If a top venue deadline comes before P6, ask the attorney whether to file earlier on the N5 design alone.

## 3. Draft claim themes (for the attorney to rewrite)
**Theme 1: N5 (lead).** A computer-implemented method for serving queries through multiple model executors, comprising:
- (a) maintaining, for each of a plurality of cells defined by task type, executor, verifier, and score band, a risk certificate including a risk limit, statistical evidence, and dependency fingerprints;
- (b) detecting a change event affecting a component, via fingerprint probes, version metadata, or a sequential test on audited outcomes;
- (c) revoking the certificates of the cells whose dependencies include that component;
- (d) routing queries mapped to revoked cells to a certified cell of a higher-capability executor or stronger verifier;
- (e) replaying stored calibration inputs through the changed component, determining equivalence of new and stored outputs, and reusing stored correctness labels for equivalent outputs;
- (f) obtaining new labels only for non-equivalent outputs and for audit samples allocated by verifier-uncertainty and traffic weights;
- (g) reissuing a certificate when an exact binomial or e-value test establishes the risk limit.

Dependent ideas:
- gated self-updates of the routing policy;
- PROVISIONAL carry-over for open-ended tasks with an audited equivalence error bound;
- cost accounting of fail-safe overhead.

**Theme 2: N1.** Selecting, per generator tier and score band, a verifier and an acceptance threshold based on audited tier-conditional false-accept rates, where the delivered-risk certificate is computed end-to-end without assuming generator–verifier independence.
- Dependent idea (N1c, D-089; prior-art search 2026-10-07: consensus/voting before escalation is prior art — MoT cascades, Semantic Agreement, CascadeDebate, LLMs-as-a-Jury — so only the certified-mode + revocation-dependency combination is a candidate, dependent claim only): when two cheap generators disagree, a locally executed voter model selects one of their answers by agreement; the selection path is a certifiable mode admitted only when every calibration item that can reach it has a recorded vote, chosen per task family by the fixed-sequence test, and the voter is a dependency fingerprint of exactly the cells whose path reaches it (N5 revocation on voter change). Technical effect: the strongest remote model is invoked for fewer queries (measured: 74% lower API cost than strong-only at equal accuracy, 2026-10-06).

**Theme 3: N2.** Multi-turn routing in which entry boundaries and separate switch-up/switch-down boundaries form a hysteresis band, calibrated from measured handoff drift and cache-loss cost, certified at session level.

**Technical-effect framing** (useful for software-patent rules in several jurisdictions): fewer labeling and model-invocation operations for maintaining reliability; less compute and energy per correct answer; detection of silent model substitution; bounded escalation load.

## 4. Invention disclosure template (fill in at P6)
1. Title; inventors; dates of conception (link docs/commits).
2. Problem and prior art (from [04](04_PRIOR_ART.md)), and why the closest works don't solve it.
3. Detailed description: architecture ([06](06_SYSTEM_ARCHITECTURE.md)), cells, lifecycle, algorithms ([08](08_MATH_AND_CALIBRATION.md)), flowcharts.
4. Variants and alternatives (different tests, equivalence functions, fail-safe policies).
5. Experimental evidence (E1–E6 tables, MEASURED, with run ids).
6. Commercial uses (API gateways, agent tool servers, enterprise LLM platforms, on-device/edge hybrids).
7. Any planned disclosures and their dates.

## 5. Paper plan
- **Working title options:**
  - "Certificates That Heal: Keeping Risk Guarantees Valid in Routed LLM Systems Under Change"
  - "Self-Healing Risk Certificates for LLM Cascades"
- **Type:** empirical systems paper with theory.
- **Candidate venues:** MLSys, ACL/EMNLP (main or Findings), NeurIPS/ICLR (if the theory is strong); workshops on reliable or efficient ML as a fallback. Decide at P8 based on results and deadlines.
- **Outline:**
  1. Introduction: certificates expire silently; three motivating failures (verifier blind spot, model swap, drift).
  2. Related work (from 04).
  3. Problem setup: cells, epochs, guarantees (G-rel/G-abs).
  4. Method: N1 (verifier-aware cells), N2 (session hysteresis), N5 (lifecycle: revoke, fail-safe, replay, carry-over, audit, e-process). Engineering extensions with ablations: train-pruned ladders (D-085), skipping checks that must fail (D-086), code differential testing v2 (D-087), certified local tie-break voter (N1c, D-089).
  5. Theory: Lemma B, Proposition C, Theorem A with its detection-delay term.
  6. System: CASCADE architecture, net-cost ledger.
  7. Experiments: baselines, E0–E6, ablations, Stage A vs B, energy.
  8. Limitations and negative results.
  9. Conclusion.
- **Key figures:**
  - delivered error over time under E1/E6 (static vs self-healing);
  - labels per recertification vs flip rate;
  - net-cost breakdown stacked bars;
  - β heterogeneity heatmap (tier × verifier);
  - switch-count vs violation for N2.
- **Authorship and acknowledgements:** decided by the owner (and advisor, if any). Cite all reused works. The owner will contact the authors of reused code personally.
