# Documentation Index

Last updated: 2026-11-03. Every doc has one owner topic. When something changes, edit the owning doc and link to it from the others; don't duplicate content.

## Reading order for a new session
1. [../CLAUDE.md](../CLAUDE.md): rules, status, environment
2. [20_SESSION_LOG.md](20_SESSION_LOG.md): what has happened so far
3. [03_NOVELTY.md](03_NOVELTY.md): what we are actually inventing
4. [05_NOVELTY_SYSTEM_MAP.md](05_NOVELTY_SYSTEM_MAP.md): where each novelty point lives in the system
5. [13_ROADMAP.md](13_ROADMAP.md): which phase we are in

## All documents

| # | File | Owns |
|---|---|---|
| 00 | [00_INDEX.md](00_INDEX.md) | This map |
| 01 | [01_PROJECT_CHARTER.md](01_PROJECT_CHARTER.md) | PID: purpose, scope, deliverables, success criteria, roles |
| 02 | [02_THESIS_AND_CLAIMS.md](02_THESIS_AND_CLAIMS.md) | Thesis, the claim ledger, what we do NOT claim, wording rules |
| 03 | [03_NOVELTY.md](03_NOVELTY.md) | N1–N5 in full: gap, mechanism, proof target, experiment, kill criterion, ratings |
| 04 | [04_PRIOR_ART.md](04_PRIOR_ART.md) | Every related paper/repo with links, what it lacks vs us, search log |
| 05 | [05_NOVELTY_SYSTEM_MAP.md](05_NOVELTY_SYSTEM_MAP.md) | Novelty → stage → module → tables → config → phase → metric → ablation flag |
| 06 | [06_SYSTEM_ARCHITECTURE.md](06_SYSTEM_ARCHITECTURE.md) | End-to-end flow, data plane vs control plane, sequence diagrams |
| 07 | [07_BACKEND_ARCHITECTURE.md](07_BACKEND_ARCHITECTURE.md) | Package layout, interfaces, SQLite schemas, config files, error handling |
| 08 | [08_MATH_AND_CALIBRATION.md](08_MATH_AND_CALIBRATION.md) | Notation, LTT calibration, N1–N5 formalism, theorem targets, sample sizes |
| 09 | [09_UI_SPEC.md](09_UI_SPEC.md) | Gold/black/gray animated UI: screens, components, tokens, motion, event contract |
| 10 | [10_INTEGRATIONS.md](10_INTEGRATIONS.md) | OpenAI-compatible API, MCP server, Claude Code / Antigravity, local model backends, pip extras |
| 11 | [11_DATA_AND_EVALUATION.md](11_DATA_AND_EVALUATION.md) | Datasets, splits, baselines, ablations, change-event experiments, metrics |
| 12 | [12_COST_ENERGY_LEDGER.md](12_COST_ENERGY_LEDGER.md) | Net-cost model, prices.yaml, ledger schema, energy measurement, break-even |
| 13 | [13_ROADMAP.md](13_ROADMAP.md) | Phases P0–P9 + product track U0–U3, done criteria, current status |
| 14 | [14_REUSE_PLAN.md](14_REUSE_PLAN.md) | What we pull from existing repos, licenses, attribution |
| 15 | [15_DECISIONS.md](15_DECISIONS.md) | Decision log (ADR-style) |
| 16 | [16_RISKS_AND_ASSUMPTIONS.md](16_RISKS_AND_ASSUMPTIONS.md) | Assumptions (this is the spec's `ASSUMPTIONS.md`) and the risk register |
| 17 | [17_IP_AND_PUBLICATION.md](17_IP_AND_PUBLICATION.md) | Patent/paper strategy, disclosure rules, draft claims, paper outline |
| 18 | [18_GLOSSARY.md](18_GLOSSARY.md) | Every term and symbol |
| 19 | [19_OPEN_QUESTIONS.md](19_OPEN_QUESTIONS.md) | Unanswered questions blocking or shaping work |
| 20 | [20_SESSION_LOG.md](20_SESSION_LOG.md) | Chronological log of sessions and outcomes |
| 21 | [21_ENGINEERING_STANDARDS.md](21_ENGINEERING_STANDARDS.md) | Clean-code rules, layering, testing, tooling |
| 22 | [22_SECURITY_AND_KEYS.md](22_SECURITY_AND_KEYS.md) | Keys, code-execution isolation, local server security, privacy |
| 23 | [23_ORIGINAL_SPECS.md](23_ORIGINAL_SPECS.md) | Summary of the two source specs the user supplied, and how they were reconciled |
| 24 | [24_MEASURED_RESULTS.md](24_MEASURED_RESULTS.md) | All results measured on real models: headline, guarantee validity, N5 on real outputs, ablations, limits |
| — | [failure_mining.md](failure_mining.md) | Failure-mining template; filled in after every run |
| — | [CLOUD_RUN.md](CLOUD_RUN.md) | Cloud runbook for the hard-benchmark labels (superseded by D-122 workflows) |
| — | [DAILY_TRAINING_COMMITS.md](DAILY_TRAINING_COMMITS.md) | The owner's daily commit generator (not part of CASCADE) |

## Doc rules
- Dates are absolute (YYYY-MM-DD).
- Every number is labeled MEASURED, ESTIMATE, TARGET, or ASSUMPTION.
- Links to prior art go in 04 only. Other docs refer to them by short name.
