# N2 switch matrix (CoQA, MEASURED 2026-11-03)

Own-history accuracy: t1a 75.6%, t1b 82.9%, t3a 82.4%

| handoff A -> B | n | spoiled (B right alone, wrong after A) | fixed | drift | 95% CI |
|---|---|---|---|---|---|
| t1a -> t1b | 150 | 8 | 1 | 5.3% | 2.7%-10.2% |
| t1a -> t3a | 150 | 4 | 4 | 2.7% | 1.0%-6.7% |
| t1b -> t1a | 150 | 1 | 7 | 0.7% | 0.1%-3.7% |
| t1b -> t3a | 150 | 3 | 1 | 2.0% | 0.7%-5.7% |
| t3a -> t1a | 150 | 6 | 4 | 4.0% | 1.8%-8.5% |
| t3a -> t1b | 150 | 2 | 5 | 1.3% | 0.4%-4.7% |

drift_down (to a weaker executor) = 0.020 (n=450); drift_up (to a stronger one) = 0.033 (n=450)
policy.yaml: session_drift_down: 0.020, session_drift_up: 0.033, session_drift_source: "switch-matrix 2026-11-03"
