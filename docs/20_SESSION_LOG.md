# 20 — Session Log

Append one entry per working session: what was done, what was decided, what comes next.

## Session 1 — 2026-10-02 — Planning, novelty search, documentation

**Context.** The owner is starting two separate projects. This one is CASCADE (the other is unrelated). The owner supplied two source specs, summarized in [23](23_ORIGINAL_SPECS.md), and asked to plan before building.

**1. Spec review.** Summarized the spec. Flagged these issues:
- the break-even gate was placed after the estimator (fixed: S3a/S3b);
- "error among delivered answers ≤ ε" is infeasible without abstention or a relative definition (proposed G-rel);
- doc 2's risk math was invalid (Hoeffding + argmin over many thresholds, so we switch to LTT + exact binomial);
- the verifier blind-spot definition was inconsistent between the docs (fixed to P(pass | wrong));
- label cost (running all tiers) is the biggest cost driver;
- benchmark saturation (add harder sets);
- Windows sandbox limits.

Environment found: Windows 11, Python 3.13.13, RTX 3050 Laptop 4 GB, no Docker, empty folder.

**2. Owner clarifications.**
- The API comes from a third-party aggregator key with many models, provided after the build. No budget cap.
- The software should be pip-installable and runnable against a big local model on the lab GPU.
- Interfaces: an MCP/connector for Claude Code, Antigravity, and others; plus its own animated gold/black/gray UI (chat; the user pastes an API key; all requests go through CASCADE).
- The owner said no sandbox is needed.
- Core idea as the owner described it: a 1–10 score maps to normal/medium/hard, decimals (2.35 vs 2.65) pick the model within a tier; context window, internal process, and error handling are the intended novelty; answers are concise unless the question is hard.
- Pull existing repos and datasets (about 70% automated).
- Purpose: patent + paper. Check novelty first.

**3. Novelty search, round 1** (about 30 queries). The base architecture is not novel; every component has 2025–2026 prior art. Proposed N1 (verifier-aware certificate), N2 (session hysteresis), N3 (executor lattice), N4 (risk-controlled brevity). The owner accepted these.

**4. Novelty search, round 2** (the owner asked for one "ultra strongest" untouched gap).
- Rejected or crowded: label-free judge accuracy, agent risk budgets, precision routing, context routing, strong-decides/cheap-explains, off-policy routing.
- Found PriceCheck (2026-09-27), which overlaps N1, and DRS (2026-09), which neighbors N5.
- Proposed **N5, Self-Healing Risk Certificates**.

**5. Ratings.**
- Base idea: 2/10 novelty (8/10 as a product).
- N5: 7.5. N1: 6.5. N2: 6.5. N4: 5.5. N3: 4.5. Overall: about 6.5–7.
- Recommendation: N5 leads, with N1 and N2 as enablers. **The owner agreed.**

**6. Documentation.** Created CLAUDE.md, README.md, and docs 00–23 plus failure_mining.md. Computed calibration sample sizes: ε=0.05, δ=0.1 needs about 290 labels per cell (exact) vs about 2,320 (Hoeffding).

**Decisions:** D-001 … D-018 ([15](15_DECISIONS.md)).
**Open:** Q1–Q18 ([19](19_OPEN_QUESTIONS.md)). P0 is blocked on Q1–Q3.
**Next:** the owner reviews the docs, answers Q1–Q3, and approves P0. Then build P0 exactly per [13](13_ROADMAP.md).

## Session 1 (continued) — 2026-10-02 — Phase P0 build

**Owner input:**
- Repo: github.com/VarshithRao101/cascade (verified PRIVATE).
- Choices delegated ("your wish").
- Work phase by phase in parts; test each part; run an end-of-phase check; wait for "next".
- Auto-push every change with a script.
- Full authorization to pull repositories (MCPs available on request).
- After P0, list the repos needed.

**Decisions:**
- D-019: name `certcascade`.
- D-020: Python 3.13 venv, because the 3.12 install on the laptop is broken.
- D-021: autosync pushes only while the repo is private.
- D-022: phase workflow.

**Built:** P0 parts 0.1–0.9 (see [13](13_ROADMAP.md) "P0 completion record"). 42 tests passing; smoke suite and real server verified.

**Next:** wait for "next" → P1 (real baselines + labels). P1 needs from the owner:
- the aggregator base URL;
- its model list and prices;
- the API key, entered via env/keyring (never in chat).

## Session 1 (continued) — 2026-10-02 — Phase P1

**Owner:** "next, yes install node.js".

**Built:** parts 1.0–1.7 (see the [13](13_ROADMAP.md) P1 record). 86 tests passing. The end check ran label collection and baselines on the real datasets with mock executors, and verified the UI in the browser.

**Decisions:** D-023 … D-027; D-012 confirmed.

**Findings:**
- The calibration splits hold about 330–350 items per dataset, while a cell needs about 290 labels. Cells must start coarse in P2.
- RouteLLM BERT router CPU overhead: p50 89 ms, p95 236 ms.

**Next:** the owner provides aggregator details + key, then the real run:
1. `cascade labels --dry-run`
2. `cascade labels --approve <code>`
3. `cascade baselines`

P2 starts on "next".

## Session 1 (continued) — 2026-10-02 — Phase P2

**Owner:** "next" (no API key yet), so P2 was built and checked on mock labels.

**Built:** parts 2.1–2.7 (see the [13](13_ROADMAP.md) P2 record). 107 tests passing.

**Decisions:** D-028 … D-032.

**Key findings:**
- All families certified. D-lite is 14% cheaper than strong-only on validation, with 3.2% excess error (limit 5%).
- Margin rule ablation: ON is safer and cheaper on mocks.
- The width of u is the main savings lever.
- The cold-start bug was found and fixed.

**Next:** P3 (concise controller + N4) on "next". The real-model run needs the aggregator details + key.

## Session 1 (continued) — 2026-10-02 — Phase P3

**Owner:** "next" (still no API key), so P3 was built and checked on mock labels.

**Built:** parts 3.1–3.6 (see the [13](13_ROADMAP.md) P3 record). 125 tests passing.

**Decisions:** D-033 … D-037.

**Key findings:**
- N4 cuts output tokens by 47% vs always-L3, within ε_len, with 0 violations.
- The naive length target was biased; per-class probability models fixed it.
- vs the default prompt, N4 uses +16% tokens, an unresolved mock artifact.
- ruff's SIM905 rule collapses `"...".split()` stopword strings into 400+ char lines; use wrapped list literals.

**Next:** P4 (verifiers, blind-spot audits, N1) on "next". Real runs need the aggregator details + key.

## Session 1 (continued) — 2026-10-02 — provider connected, Phase P4

**Owner:** "api key is given in env example and end point is https://motapis.com/v1 and connect this and go for next part", then "continue, and after this part continue next part".

**Provider:** motapis (new-api gateway) connected via `CASCADE_AGGREGATOR_KEY` in the gitignored `.env`. The key had been placed in the tracked `.env.example`; the autosync guard blocked the commit, the key was moved to `.env`, and `.env.example` was restored (no commit ever contained it). Pings, tiers and prices: D-038 … D-040. Dry runs: pilot `9887b389`, full `5313727b` (Q19). Note to the owner: the key value passed through this chat session; rotate it if that is a concern.

**Built:** P4 parts 4.1–4.5 (see the [13](13_ROADMAP.md) P4 record). 170 tests passing.

**Decisions:** D-041 … D-045.

**Key findings (mock + synthetic):**
- Naive verifier-gated cascades violate ε every time (silent failures 8%).
- N1 holds by construction; risk-ordered LTT made it 34% cheaper than cost order.
- Global-beta composition holds in the mock world (cheaper than N1: an honest negative) but breaks under strong miss-error correlation in the controlled simulation (75% of seeds vs 0% for N1).
- Pitfalls: bash heredocs mangle `\n` inside Python string literals; write patch scripts with the Write tool. Running `python -` without stdin hangs the shell.

**Next:** owner approval for real labels (Q19); P5 (session hysteresis N2, pre-filter, break-even) on "next".

## Session 1 (continued) — 2026-10-02 — Phase P5

**Owner:** "how many parts in total" (answered: 10 research phases P0-P9, 5 done; product steps U0-U3), then "5" (start P5).

**Built:** P5 parts 5.1-5.6 (see the [13](13_ROADMAP.md) P5 record). 209 tests passing.

**Decisions:** D-046 … D-051.

**Key findings (mock + synthetic):**
- Per-turn certified routing breaks inside sessions once handoff drift exists (20/20 re-splits above ε); this is the N2 problem statement, shown under an ASSUMED drift.
- The session certificate needs far more calibration sessions than the mock splits provide; N2 fell back to the strongest after turn 1. Pinned sessions were as safe and cheaper: an honest negative for N2 on mocks.
- The end-of-phase check caught a real reporting bug: replays ignored the N1 verify/escalate path (D-051).
- Gates never fired on mocks; pre-filter severity floor hits 0.7% of benchmark items.

**Next:** owner approval for real labels (Q19); P6 (N5 self-healing certificates, the lead novelty) on "next".

## Session 1 (continued) — 2026-10-02/03 — Phase P6 (N5)

**Owner:** "till now hows going rate out of 10" (answered ~6.5/10: strong engineering, no real-data evidence yet, N5 not built), then "next", then "Try again" after an interruption (work resumed; the autosync watcher had stopped with the app restart and was restarted).

**Built:** P6 parts 6.1-6.6 (see the [13](13_ROADMAP.md) P6 record). 240 tests passing.

**Decisions:** D-052 … D-057.

**Key findings (mock + synthetic events):**
- N5 removes the post-change violations that static certificates suffer (E1, E3, E6m) at 1.14-1.30x cost after the change.
- Carry-over savings: 97% for a small update, 65% for a large one, 39% for a large silent swap.
- Canary probes are what catch silent swaps; the e-process alone is slow (honest negative for the "e-process as primary detector" story).
- Bugs found by the phase checks: stale cells of superseded calibrations; cells depending only on probe fingerprints ignored announced metadata changes; the stream harness gave methods different streams (fixed).

**Next:** owner approval for real labels (Q19); P7 (integration hardening: MCP server, UI screens, packaging) on "next".

## Session 1 (continued) — 2026-10-03 — Phase P7

**Owner:** "next" (P7), then "next ?" while P7 was finishing (completed and reported).

**Built:** P7 parts 7.1-7.6 (see the [13](13_ROADMAP.md) P7 record). 248 tests passing.

**Decisions:** D-058 … D-063.

**Key findings:**
- The doctor exposed that the real config pointed at mock-world artifacts (shared `runs/artifacts`); fixed with per-world artifacts and a foreign-policy guard (D-061).
- MCP cold start was 26.5 s with the estimator; background warm-up cut the handshake to 2.7 s.
- MCP SDK 2.x renamed FastMCP to `MCPServer` (`mcp.server.mcpserver`).
- `| head` on a typer/rich command breaks the Windows console writer (OSError 22); not a CASCADE bug.

**Next:** owner: approve real labels (Q19) and register the MCP server (Q28). P8 (Stage B, lab GPU) needs the lab GPU details (Q10) and "next".

## Session 1 (continued) — 2026-10-03 — real API testing on the owner's laptop

**Owner:** testing at home first ("make our system very very strong and test with API calling"), then demonstrate to the HOD, then file; asked whether N5 is the patentable method (yes: N5 core claim, N1 supporting; attorney + professional search needed; keep the HOD demo internal). Approved the pilot and then the full label run; added a second motapis key.

**Real-model findings so far (MEASURED):**
- gpt-6-astra rejects temperature 0 while reasoning (every call failed) -> per-model sampling settings (D-064); LiteLLM's retry path needed `tenacity`.
- Math grader false negatives on bare-LaTeX answers -> parse fallback + free `labels-regrade` (D-065; 2 labels fixed).
- ~40 parallel calls -> provider 429 "Too many requests at once" + 503 for all models; an executor error crashed requests -> concurrency gates, backoff, key pool, serving failover (D-066).
- Background-job stops in this environment killed only the shell wrapper; orphaned workers kept calling the API. Label jobs now run as separately started processes with recorded PIDs.
- Pilot accuracy (validation of plumbing, small n): t1a ~94%, t1b ~88%, t2a ~98%, t3a ~95%; grok-4.6 code tasks take 70-85 s each (hidden reasoning ~1.5-2k tokens even with small max_tokens).
- Scoop re-check (Q26): no direct prior art for N5; GhostPrint (fingerprint spoofing) noted as a threat (docs/04).

**Keys and label run (2026-10-03 afternoon, MEASURED):**
- Laptop shutdown (12:44) and a Windows-update reboot (14:44) killed the label job; jobs are now started detached (WMI) and survive app restarts but not reboots — after a reboot, relaunch with the same approval code (resumes, nothing redone).
- motapis free tier: 2M tokens/day and 20M/month PER ACCOUNT, reset 00:00 UTC; free keys only (made with "+ Free key"). "Daily limit reached" refusals were often temporary -> keys now rest 30 min instead of being retired for the day (D-071); all keys run in parallel (D-070). Keys 6-9 are paid-type keys on $0 accounts; the dashboard blocks further free keys ("too many slots on the same network") — we do NOT work around this. Keys 1 and 2 later reported "Free quota used up".
- Label order changed to finish half-done items, then round-robin over dataset/split (D-072): the old order would have left a quota-limited day with almost only GSM8K.

**A-to-Z test chain on a frozen snapshot (4,202 labels; 869 items answered by all 4 executors, ~91% GSM8K; free checks only, no judge):** world `runs/snap_20261003` (own db + artifacts), logs in `runs/snap_20261003/logs`.
- Full pytest suite PASS; doctor OK; 14,413 free verifier labels (vis-tests, arith, agree-t1a/b), 0 errors, $0.
- Calibration: only the `math` family had enough complete items: CERTIFIED (n=204 calibration, eps 5%, delta 10%). MC and code families: too few complete items -> not calibrated.
- Validation (n=36, small): D accuracy 97.2% = strong-only 97.2%, cost $0.139 vs $2.20 per 1k queries (6% of strong-only). 20 re-splits: D-lite 3/20 raw exceedances (0 significant), N1 0/20 at median 22% of strong-only cost, global-beta (pooled blind spot) 10/20 -> first real evidence for the tier-conditional N1 claim, math only, small n.
- Baselines (n=66): cheapest-only 97.0% vs strong-only 95.5% (CIs overlap): the labelled sample is too easy to separate tiers; harder families are needed for meaningful savings claims.
- Verifier audits (math): agreement checkers miss 18-67% of wrong answers (UCB up to 0.98, small n); arith rejects many correct answers (phi 0.35-0.98) -> weak on GSM8K-style text.
- Not evaluable yet: N2 (no measured switch matrix), N4 (no length labels), N5 on real models. Two crashes found (evaluate-length / evaluate-n2 tracebacks on missing inputs) -> now clean messages.

**Second A-to-Z run (snapshot `runs/snap_20261003b`, 4,746 labels, 1,125 complete items: 852 GSM8K, 92 MATH-500, 96 MMLU-Pro, 85 code), after fixes D-072..D-077:**
- pytest PASS, doctor OK, free verifiers 0 errors. Calibration: math CERTIFIED (n=258, k=5); code and factual (MMLU-Pro) pooled, NOT certified (n=50 each, k=0, p=0.077 > per-family delta 0.05: too few calibration items; more labels fix this).
- Validation (n=82): A 92.7% at $3.29/1k; cheapest-only 93.9% at $0.16/1k (the strong model is NOT more accurate on this sample; t3a only 75% on MBPP+); D 91.5% (excess 3.7% < eps 5%) at $1.31/1k (40% of strong-only; uncertified families fall back to the strongest, 43% of traffic).
- 20 re-splits: N1 2/20 raw exceedances (= delta 10%), 0 significant, median cost 0.41 of strong-only; D-lite 2/20 at 0.95; global-beta 5/20 (unsafe) at 0.06. N1 keeps D-lite's safety at less than half its cost; the first run's 0/20 was partly small-sample luck.
- Real N5 probes with D-077: 4 probes per model, t2a varied on 3 canaries and t3a on 1 (genuine noise), no truncation, 0 false alarms, all cells adopted their baselines.

**2026-10-03 21:20 IST — paused by the owner** at 5,106 / 12,020 labels (free quotas of keys 1-5 nearly used; reset 00:00 UTC = 05:30 IST). Resume: `cascade labels --approve 5313727b --workers 40` (detached), nothing is redone. Snapshots for testing: `runs/snap_20261003` (4,202 labels) and `runs/snap_20261003b` (4,746 labels).

**Third A-to-Z run (snapshot `runs/snap_20261004`, 7,260 labels; 2026-10-04 ~12:00 IST):** regrade 0 changes; free verifiers 0 errors. Calibration n=591: ALL families CERTIFIED for the first time — math (verify+escalate, n=387, k=1), factual/MMLU-Pro (pooled, verify+escalate, n=80, k=0), code (n=124, k=0, but no cheap candidate certified: strongest-only). Validation n=270: A 91.5% at $3.08/1k; cheapest-only 89.6% (excess 4.1%); N1 93.0% (excess 0.0%) at $2.10/1k (68%), 3.7% escalated, 1.1% silent failures. 20 re-splits: N1 1/20 raw exceedances (0 significant) at median 0.65 of strong-only cost; D-lite 4/20 at 1.00; global-beta (pooled blind spot) 18/20 raw, 1 SIGNIFICANT violation at 0.09 — the clearest evidence so far that tier-conditional verification (N1) is needed for a valid certificate. Bug fixed: evaluate-n1 crashed when a re-split pooled families differently (KeyError 'pooled'); a missing family is now served strong-only.

**2026-10-04 13:15 IST — label run paused at 8,266 / 12,020.** MôtAPI banned the accounts behind keys 6 and 7 ("User has been banned"); keys 1-5 had spent their monthly free quota (~2M tokens per key, resets on the 1st). Claude paused the run and recommended finishing on properly paid access (one account topped up, or the owner's Gemini key) instead of more free accounts. Third A-to-Z run (7,260 labels) already certified every family; N1 1/20 vs global-beta 18/20 exceedances.

**Fourth A-to-Z run (snapshot `runs/snap_20261004b`, 9,438 labels; 2026-10-04 ~16:45 IST):** regrade 0 changes. Calibration n=918: math CERTIFIED (verify+escalate, n=452, k=1), factual/MMLU-Pro now its own family CERTIFIED (verify+escalate, n=333, k=0), code certified strongest-only (n=133, no cheap candidate passes). Validation n=352: A 91.5% at $3.52/1k; cheapest-only 87.7%; RouteLLM-bert (tau tuned to stay within 1 pt of A on calibration) collapsed to cheapest-only, 87.7%; N1 92.6% (excess 0.3%) at $1.39/1k (39% of strong-only), 8.5% escalated, 2.6% silent failures. 20 re-splits: N1 1/20 raw exceedances, 0 significant, median cost 0.43; D-lite 0/20 at 0.93; global-beta 11/20 raw, 3 SIGNIFICANT violations at 0.11.

**2026-10-04 17:25 IST — label run STOPPED at 10,583 / 12,020 (88%).** MôtAPI banned five more accounts at 17:19 (keys 8, 9, 11, 12, 14); keys 10 and 13 had hit the 2M/day limit. Job and watchdog stopped by Claude. Free multi-account labelling is over; remaining labels need properly paid access, or the study proceeds on the 10,583 labels.

**Fifth A-to-Z run (snapshot `runs/snap_20261004c`, 10,583 labels = all labels before the stop; 2026-10-04 ~19:00 IST):** every step rc=0 incl. the full pytest suite; regrade 0 changes. Calibration: math (n=453, k=1) and factual (n=336, k=0) CERTIFIED with verify+escalate; code certified strongest-only (n=135). Validation n=366: A 91.0% at $3.77/1k; N1 92.1% (excess 0.5%) at $1.61/1k (43%), 9.6% escalated, 2.7% silent failures; D-lite 91.5% at $2.77; global-beta 88.5% (excess 4.9%). 20 re-splits: N1 2/20 raw (= delta), 0 significant, median cost 0.46; D-lite 2/20 at 0.77; global-beta 10/20, 2 significant at 0.09. Open gaps: code gets no cheap route; N2/N4/judge untested on real data; frozen test split unlabelled; no real N5 swap; RouteLLM baseline collapses to cheapest-only at the 1-pt tolerance (needs a cost-accuracy sweep for a fair comparison); latency unmeasured without load. Remaining 1,437 labels: auto-start 2026-10-05 05:35 on keys 10 and 13.

**2026-10-05 11:07 IST — MôtAPI labelling ended at 10,583 / 12,020.** The 05:35 auto-start never ran (the laptop was off; it booted at 11:04). On restart, keys 10 and 13 answered "User has been banned" too: every MôtAPI free account used for this project is now banned or spent. Job and watchdog stopped; no keys remain in .env. The 10,583-label matrix (snapshot `runs/snap_20261004c`) is the MôtAPI dataset.

**2026-10-05 offline sprint (no paid calls), all tests green:** D-082 code agreement by differential testing + composite verifiers (wrong code accepted 68% -> 33%; N1 re-split exceedances 2/20 -> 0/20 at equal cost; code still not certifiable for cheap tiers: honest model limit). D-083 `cascade n5-real`: silent swaps replayed on real outputs; built-in canaries missed every swap, data-driven canaries caught all four (p <= 0.0014); carry-over recert saved 73-77% of labels. D-084 `cascade pareto`: CASCADE N1 92.1% at $1.59/1k vs RouteLLM-bert 90.4% at $1.49/1k (+1.7 pts at matched cost); RouteLLM never above 91.0%. Fixes: CLI syntax slip (caught before any restart), agreement checker no longer pays a partner when a code prompt has nothing to test, recert equivalence uses the guarded math pool. New doc: docs/24_MEASURED_RESULTS.md (all real-model numbers + ablations + limits). Labelling continues on a friend's account (keys 14, 15), 10,699 / 12,020, no bans so far.

**Sixth A-to-Z run (snapshot `runs/snap_20261005b`, 10,932 labels; 2026-10-05 ~22:00 IST):** all 12 steps rc=0, pytest 336 passed. Validation n=366 unchanged (new labels went to train): N1 92.1% at $1.58/1k, 0/20 re-split exceedances (median cost 0.45); global-beta 13/20 (2 significant); RouteLLM at matched cost +1.6 pts; N5 real swaps 4/4 detected by data canaries, 73-77% recert labels saved. **Improvement D-085 (ladder pruning, snapshot `runs/snap_20261005c`):** N1 91.8% at $1.37/1k (-13% cost), 0/20 exceedances (median 0.41), +2.2 pts vs RouteLLM at matched cost; code certified with a cheap route for the first time (thin margin). Ops: label job now runs under pythonw with `--detached` (stray console Ctrl+C killed the launcher chain); watchdog liveness check fixed (it was killing healthy jobs); keys 14/15/17 active, KEY_16 banned on first use and removed; autosync stopped by the owner.

**2026-10-06 morning:** labelling had stopped at 10,994 when the app session ended (22:36). Watchdog moved to Windows Task Scheduler (owner approved; D-086). D-086 (skip agreement checks that must fail) and D-087 (code differential testing v2, chosen on train+audit) implemented and tested. Evaluation on `runs/snap_20261006` (D-085..D-087): N1 91.8% at $1.30/1k (strong-only 91.0% at $3.77 -> 66% cheaper), 1/20 raw re-split exceedances (0 significant), +2.2 pts vs RouteLLM at matched cost.

**2026-10-06 evening — D-089 local tie-break integrated and certified.** Ollama + qwen2.5:3b installed on the laptop GPU (owner approved). Pilot showed the 3B voter decides ~6% of items; integrated end to end (config, CLI `tiebreak-labels`, certification mode, live pipeline, N5 dependency, 8 unit tests; full suite green; label-plan approval code unchanged 5313727b). Certified result (validation n=366): 91.3% at $0.99/1k vs strong-only 91.0% at $3.77 (74% cheaper), 0/20 re-split exceedances, +1.9 pts vs RouteLLM at matched cost. Ops lesson: `ollama serve` started from the app sandbox had no GPU; use the Ollama tray app's server.

**2026-10-07 — seventh A-to-Z run + live calibration.** Main DB calibrated live (all 3 families CERTIFIED, 10 cells, policy pol-9e78d95925; still NOT SERVED: config is setup A per D-076). A-to-Z on `runs/snap_20261007` (11,354 labels): 13/14 steps rc=0, lint failed on one long line in `scripts/import_keys.py` (fixed after), pytest 354 passed. Validation n=366: N1 + tie-break 91.0% at $0.98/1k (strong-only 91.0% at $3.77 -> 74% cheaper), excess 2.5%, silent failures 6.3%; re-splits 0/20 exceedances (median cost 0.34); vs RouteLLM at matched cost +1.6 (eps 0.01), +1.4 (0.02), +1.6 (0.05), -0.8 (0.10). N5: data canaries detect 4/4 swaps, recert 73-78% labels saved; in one swap fail-safe was worse than static (4.1% vs 3.3%). D-090 (multiple-choice task rule) added after a live test. D-091: label job split into two parallel lanes because the t2a provider outage stalled everything.

**2026-10-07 afternoon — data frozen, release candidate 0.2.0.** Owner decision: keep the current results (D-096). Labels final at 11,750/12,020 (t2a 2,735/3,005; MôtAPI's grok down all day; xKiro/G0I/Vercel need paid plans for grok, Bluesminds/Dahl/NIM have no grok, kie.ai overbilled and was revoked; OpenRouter works but has $0 credit). Final A-to-Z (`runs/snap_20261007b`): 14/14 steps rc=0; main DB calibration identical (calibration hash 9b384e2311e0ad33, policy pol-9e78d95925, 10 cells CERTIFIED). New: `openai_responses` provider kind (D-096, 3 tests), `scripts/secret_drop.py` (masked free-form key drop), `scripts/import_keys.py` keeps placeholders and never deletes an unread key, two-lane label watchdog (D-091). Full suite 357 passed; lint clean. Package bumped to 0.2.0; wheel `dist/certcascade-0.2.0-py3-none-any.whl` installs in a fresh venv (CLI + doctor OK, UI + schema inside, no secrets). Label watchdog task disabled. Pending: owner decision on serving setup D (D-076), lab-GPU install, patent attorney before any public release.

**2026-10-07..09 — hardcore tests + fixes.** Offline suite 35/35, MCP 13/13, live battery 27 questions ($0.022, 19/20 correct). Fixed: sandbox audit-hook guard (D-098), API/epsilon/host fixes (D-098), injection + open-ended pre-filter, request deadline, `fallback` assurance (D-100), N5 traffic-mix drift monitor in sim and live (D-101/D-101b; drift windows now persist across restarts in `<artifacts>/traffic_mix_state.json`). KEY_17 banned (removed from config, kept in .env). MôtAPI grok still down (2026-10-09). Unknown new file `scripts/daily_training_commits.py` (not ours; fails lint) left untouched.

**2026-10-16 — full free test chain (`runs/snap_20261016`, 20 steps, no paid calls): all pass.** Real data (11,750 labels): 3 families CERTIFIED (10 cells); N1 91.0% at $0.98/1k vs strong-only $3.77 (74% cheaper), 0/20 re-split exceedances; headroom 1%: 91.5% at $1.19, 0/20; vs RouteLLM +1.6/+1.4/+1.6 pts (eps .01/.02/.05), -0.8 at .10; break-even gates no change. N5 real swaps: canaries 4/4; recall catches every swap-caused error (t1a/t1b 3/3, t2a 4/5 - 5th not swap-caused), 79 vs 200 recalls for t2a swaps. Recall sensitivity: probes every 50 -> <=1 bad answer, $0.10-0.19 per event; every 800 -> 14-21, $1.65-3.17. Mock: 5-seed N5 stream windows over eps (static -> N5) E1 3.4->0.0, E3 9.0->1.2, E4 2.0->0.2, E4h 6.8->0.2, E6 1.0->0.2 (drift false alarm in 1 of 5 seeds); simulate-n1: global-beta violates in 75% of seeds at full correlation, N1 0%; N2 sessions 0 violations at 0.96 cost; N4 length 48% fewer tokens, 0 exceedances. Hardcore 35/35, MCP 13/13, lint clean, pytest green.

## 2026-10-19/20 — final test, real model swap, second provider, patent set
- Autopilot moved to Task Scheduler (D-109), parallel lanes (D-110), keep-awake + no-window steps + retry hints (D-111). Lost time: PC shutdown 17:52–21:48 on 10-19 and a Windows Update restart 00:08–09:35 on 10-20.
- Main frozen test (D-114): N1 94.1% vs strong-only 94.5%, excess 1.4%, $2.16 vs $8.68 per 1k (75% cheaper; n=220, code+math).
- REAL provider model swap (D-112..D-115): MotAPI served deepseek-v4.1-flash for t1a. Detection fixes (served identity, verifier-call dependencies, placeholder adoption); 7 of 10 cells revoked; recert with 157 vs 924 labels (83% fewer); frozen test after swap: static 1.06%/$2.57, fail-safe 0.00%/$12.16, recert 1.06%/$2.39. Negatives: fixed canaries missed it, N6 kept no family, swap was an upgrade.
- Second provider x2 (D-116): all 3 families certified; frozen test n=753: N1 90.6% at $0.56 vs 90.4% at $1.44 (61% cheaper), excess 1.5%; 20 re-splits 1 raw / 0 significant.
- MotAPI keys 18/19 (owner's friend's account, consent) added.
- Patent disclosures, final set in D:\TRNT BEE\publications' (older in archive/): CASCADE_v3 (D-117), THRUFTER_v3, NEERON_v3, TREKVANA_v4. Owner's own estimates recorded in chat: novelty CASCADE 9.0, NEERON 8.0, TREKVANA 8.0, THRUFTER 7.5. No humanizer used (declined).
- Open: N2/N4 on real models; second real swap event; first-party provider; attorney review (SSRN 7554440, DISCERN); signatures and inventor details in the disclosures.

## 2026-10-25 — Research paper v1
- Owner's HOD/HoS asked for a research paper on CASCADE in the format of the school's paper-writing workshop deck (WORKSHOP ON PAPER WRITING2.pptx; all 22 slides read, including image-only examples).
- Wrote `CASCADE_Research_Paper_v1` (.docx + .pdf, 9 pages) in `D:\TRNT BEE\publications'`, editable figures in `CASCADE_Paper_v1_figures/` (D-118). All 43 references verified on arXiv; all results from docs/24, negatives included.
- Open: author names/e-mails of co-authors (yellow placeholders), AI-use declaration, target venue; do not submit before the provisional patent filing.

## 2026-10-25 (late) — baselines, proofs, hard suite, move to cloud
- Paper v2 (11 pages): proof appendix (Theorems 1, 3, 4, 6; Propositions 2, 5) and re-implemented RACER-style + CRC baselines on both providers (D-119); fail-safe text corrected; D-121 reference dependency fix found by the proof. 391 tests pass.
- Hard suite frozen (D-120): 3,242 gradable items. Pilot on provider B: t1a 14%, t1b 43%, t3a 46% correct (41 answers). Provider B's t2a is paid-only on the free plan; provider A keys out of quota.
- Owner moved the session to a Claude Code cloud session (laptop off overnight). Runbook: docs/CLOUD_RUN.md; world configs copied to config/worlds/, paper sources to paper/src.

## 2026-10-31 — hard-benchmark labels moved to GitHub Actions
- Owner: set patent and paper aside, run the hard benchmarks. The 2026-10-25 cloud run never ran; only the pilot (192 labels) existed.
- Owner approved plan 36ffe16f (7,785 calls, t1a/t1b/t3a; t2a paid-only, not included). Laptop run: 6 then 12 workers, 0 errors, ~10 labels/min at 12 workers; 12 of the first 92 new answers (t1a) cut off at the length limit.
- Early accuracy (n ~ 30 per dataset, small): t1a 0-14%, t1b 35-74%, t3a 35-71%: the hard suite separates the cheap tier clearly; t1b is close to t3a.
- Owner: laptop will be off; wants unattended runs and phone progress. Built D-122 (GitHub Actions + `data-hard-b` branch + scripts/hard_progress.py). Handoff at 365 / 7,785 labels. Waiting on the repo secret CASCADE_XKIRO_KEY (owner).
- Worktree dev server: `.venv` linked to the main checkout's venv (junction, gitignored).
- Owner ran `scripts/push_github_secrets.py` (keys sealed with the repo's Actions key; values never shown). Cloud label run started 11:26 UTC; 14.2 labels/min (vs ~10 on the laptop); 576 / 7,785 at the first save. Progress now saved every 30 min (owner saw 0s before the first save).
- D-123: nightly cloud test chain (22 free steps, Linux nightly + Windows Sundays) on the private `data-testworld` branch. First run started 2026-10-31 11:47 UTC.
- First cloud test run: 24/26 steps on Linux and Windows. Fixed: autosync-guard false positive on answer_cert.py (failing since 2026-10-25), Windows-only CLI test path (sysconfig scripts dir), simulate-n1 has no --config-dir. Rerun 2026-10-31 16:43 UTC: **0 failed steps on Linux and Windows**.
- Hard labels at 17:12 UTC: 5,042 / 7,785 (64.8%), 14/min; first 320-min run chained into the next automatically. Early accuracy: t1a 13-42%, t1b 47-86%, t3a 48-83% (t1b >= t3a on every hard dataset so far).

## 2026-11-01 — hard labels done, judge run in the cloud
- Labels 7,785 / 7,785 at 01:29 UTC (D-124 has the accuracy table); nightly tests passed (GitHub started the 20:30 cron at 23:29).
- Owner approved judge plan 61eba569; `hard-verify` workflow started 04:57 UTC (plan check passed).
- Owner chose A (tie-break), C (N2/N4), D (second provider) and "everything free". Built D-125 (free-minutes queue + budget; tests weekly) and D-126 (N2 CoQA collector + switch matrix, 4 tests). Queue started N4 on x2 at 05:49 UTC; hard_A follows. Tie-break votes running on the laptop GPU. Judge early finding: cohere judge passes 78% of WRONG hard answers (weak verifier on hard sets); vis-tests 14%.

## 2026-11-03 — A-to-Z status check, everything paused, cloud bugs fixed
- Owner: "study this folder a to z and inform the progress", then "first stop all the tests and fix all the bugs".
- Found: N2 switch matrix DONE (3,600 / 3,600; drift down 2.0%, up 3.3%; D-126). hard_B judge stuck at 2,190 / 7,785 since 11-01 (approval code changed on resume). N4 wrongly marked done at 18,916 / 31,560 (all-quota rerun counted as complete); its follow-ups failed (no estimator in the cloud install). hard_A 0 / 10,380 (MotAPI keys 14/18/19 retired for the day). Laptop tie-break votes for hard_B stopped at 328 (11-01). Budget: 945 of 1,600 queue minutes used by 11-03; hard-verify was not counted. Provider monitor probes killed by console close (8/8 on 11-03). Main world: 10 cells REVOKED since 10-19 (D-113). 4,434 of 4,734 commits are daily-training-commits filler.
- Done (D-127): cloud schedules/push triggers off (manual runs only), local CASCADE tasks disabled; fixes (a)-(f) in D-127 with tests (judge plan code survives resume; queue completion rule). Judge plan code back to the approved 61eba569 on the cloud state. n4_x2 set back to run (queue paused).
- Tests (fresh worktree): 393 passed, 12 skipped (7 need the mock world, 5 need pulled datasets), 0 failed; lint clean. Autosync watcher not running (owner stopped it 2026-10-05); not restarted.
- Open: owner restart order (judge first or N4 first: they share the xKiro daily quota); hard_A quota; main-world recalibration; tie-break votes on the laptop GPU; patent filing before the paper.
- Paper v2 reviewed (owner asked for an acceptance rating): rigorous and honest; main weakness the easy benchmarks (cheapest within ~2 pts of strongest). Owner: "Yes, restart judge" -> D-128 (hard-verify every 3 h; everything else still paused).
- Restarted judge run (15:10 UTC) made no calls: both xKiro keys report "today's free-model token quota" (N4 used it that morning). Replaying the run locally on the cloud state showed it also FROZE: the arith verifier computed exact huge powers holding the GIL, and SymPy agreement checks left stuck threads (D-129). After the fixes the same replay saved ~3,000 free verifier rows in 15 min (before: 0); the rest is sandboxed code checks, slow on Windows.

## 2026-11-04 — paper v3 (final candidate) and hard-suite results
- Owner: stop everything; final strongest paper, 8-9 pages, IEEE format, low plagiarism and "zero AI", delete v2,
  keep the highlighted placeholders, AI statement "not used for drafting". Two weeks before submission; target Q3/Q2.
- Done: hard-verify paused again (the push cancelled the running cloud run, D-130). Hard suite completed and
  evaluated locally for free (D-131, docs/24): all families certified, validity held where pooled/CRC broke,
  but only 3% saving (RACER-style 37%); a symmetric pruning ablation gives 60.9% at 0.58 cost (post hoc).
  Two more fixes: arith power towers, hard_B config without t2a.
- Paper v3 built (9 pages incl. references, 42 refs, abstract 250 words): new tighter text, one comparison table,
  proofs folded into Section III-E, hard-suite section and N2 handoff drift added, research-design flowchart kept.
  v2 moved to the Recycle Bin. Declined: writing that no AI was used for drafting (untrue) and tools meant to
  defeat AI detectors; the highlighted AI statement is truthful (IEEE allows disclosed AI use).
- Open: owner fills placeholders; patent filing before publication; two-week plan (hard frozen test, judge,
  second real change event, symmetric pruning confirmation, provider A hard suite).
