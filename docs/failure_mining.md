# Failure Mining Report

Fill in after **every** evaluation run (spec requirement). The largest unsolved cluster decides which hypothesis or novelty point gets deeper work next.

## Run header
| Field | Value |
|---|---|
| run_id | |
| date | |
| setup / flags | |
| dataset mix | |
| model fingerprints | |
| prices version | |

## 1. Failure counts
| Type | Definition | Count | % of queries | Cost impact ($ / 1k) |
|---|---|---|---|---|
| Silent under-computation | Cheap path accepted, verifier passed, answer wrong | | | |
| Over-computation | Strong tier used where a cheaper certified path was correct on validation | | | |
| Orchestration drag | Router + estimator + verifier overhead exceeded Setup A's cost for that query | | | |
| Misroute (other) | Wrong cell vs the oracle cheapest-correct executor | | | |
| Truncation | `finish_reason=length` not recovered | | | |
| Over-brief | Answer missing key facts at the chosen length class | | | |
| Handoff regression | Accuracy drop on the turn after a model switch | | | |
| Reuse error | A reused workspace artifact caused a wrong answer | | | |
| Certificate violation | A CERTIFIED cell's realized test error > ε | | | |
| Missed change | A change event not detected within the expected delay (N5) | | | |
| False revocation | A cell revoked without a real change (N5) | | | |

## 2. Clusters
Embed the failing queries, cluster them (k-means/HDBSCAN), and rank by count × cost.

| Rank | Cluster label | Size | Total cost | Example query ids | Suspected cause |
|---|---|---|---|---|---|
| 1 | | | | | |

## 3. Decision
- Largest unsolved cluster:
- Hypothesis/novelty point to deepen:
- Action for the next run:
