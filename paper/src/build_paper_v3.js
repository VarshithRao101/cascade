// CASCADE research paper v3 (2026-11-04): the submission version, 8-9 pages, IEEE two-column A4.
// Same structure as v2 (workshop deck), rewritten and tightened: one comparison table instead of
// two, the proofs folded into Section III-E, three charts dropped, and two new measured results
// (the hard benchmark suite, D-131; multi-turn handoff drift, D-126).
// Every number comes from docs/24_MEASURED_RESULTS.md, docs/15_DECISIONS.md and the run reports.
const fs = require("fs");
const path = require("path");
const L = require("./lib.js");
const { D, FONT, PAGE, GAP, P, BUL, H1, H2, figure, table, eq, M, algorithm, referenceList, runs } = L;
const { Document, Packer, Paragraph, TextRun, AlignmentType, SectionType, Footer, PageNumber,
  MathSubScript, MathSuperScript, MathSubSuperScript, MathFraction, MathSum, MathRoundBrackets } = D;
const H = require("./hard_results.js");

const OUT = process.argv[2] || path.join(__dirname, "CASCADE_Research_Paper_v3.docx");
const sub = (b, s) => new MathSubScript({ children: [M(b)], subScript: [M(s)] });
const sup = (b, s) => new MathSuperScript({ children: [M(b)], superScript: [M(s)] });
const frac = (n, d) => new MathFraction({ numerator: n, denominator: d });
const br = (c) => new MathRoundBrackets({ children: c });

// =====================================================================================
// Front matter (one column)
// =====================================================================================
const front = [];
front.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 160 }, children: [new TextRun({
  text: "Self-Healing Risk Certificates for Cost-Efficient Routing of Large Language Models under Silent Model Substitution",
  font: FONT, size: 44 })] }));
front.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 20 }, children: runs(
  "Polasani Varshith Rao^1^, {{[Faculty guide name]}}^1^, {{[HOD / HoS name, if co-author]}}^1^", { size: 22 }) }));
front.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 20 }, children: runs(
  "^1^*School of Computer Science and Engineering, Lovely Professional University, Phagwara, Punjab 144411, India*", { size: 18 }) }));
front.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 220 }, children: runs(
  "ravindarraodevarneni@gmail.com, {{[co-author e-mail]}}", { size: 18 }) }));

// =====================================================================================
// Body part A (two columns, before the wide Fig. 1)
// =====================================================================================
const A = [];
const ABS = "Routing each query to the cheapest adequate large language model can cut serving cost several-fold, but existing routers either give no bound on the errors they add or compute one once and assume that the models behind it never change. Yet providers replace models behind unchanged names, verifiers are swapped and traffic drifts. We present CASCADE, an orchestration layer whose error guarantee repairs itself. For each task family, an exact binomial test over the whole route, verify and escalate pipeline certifies that the excess error over the strongest model stays below a chosen limit; each generator tier has its own audited verifier, and generator and verifier errors need not be independent. The certificate is split into cells that record every component they rely on, including the models a verifier calls. When a watcher detects a change, only dependent cells are revoked, their traffic falls back to the strongest model, answers issued while the change went unnoticed are recalled, and recertification labels only the answers that changed. On two providers and 34,567 graded answers, CASCADE held its 5% limit on frozen tests at 75% and 61% lower cost than the strongest model. " + H.abstractClause + " When a provider silently replaced one of our models, CASCADE flagged it without labels, revoked exactly the seven dependent cells and recertified them with 83% fewer labels than recalibration.";
A.push(new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 100, line: 230 }, children: [
  new TextRun({ text: "Abstract—", font: FONT, size: 18, bold: true, italics: true }), ...runs(ABS, { size: 18, bold: true })] }));
A.push(new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 120, line: 230 }, children: [
  new TextRun({ text: "Index Terms—", font: FONT, size: 18, bold: true, italics: true }),
  ...runs("large language models, model routing, model cascades, distribution-free risk control, model substitution, recertification, verifier blind spots, LLM operations.", { size: 18, bold: true })] }));

// ---------------- I. Introduction
A.push(H1("Introduction"));
A.push(P("Which model answers a question is now an economic decision as much as a technical one. On the first of the two providers in this study, answering 1,000 benchmark questions with the strongest model cost US$3.77, while the cheapest model cost US$0.13 and was wrong only slightly more often. Routers and cascades exploit such gaps: they send each query to a model that seems adequate and escalate when the answer looks doubtful [@routellm,frugal,automix,survey]."));
A.push(P("Saving money this way means accepting some worse answers, and whoever depends on the system needs to know how many. Distribution-free risk control gives that number: thresholds are calibrated on graded examples so that the added error stays below a chosen level with high probability [@racer,ccascade,pricecheck,routenlp]. Such a guarantee is computed once, however. It holds only while the models, the verifiers and the incoming questions look as they did at calibration time."));
A.push(P("In a deployed system that condition does not last. Gateways and providers update or replace models while keeping their names; black-box tests can detect some of these substitutions [@iris,onetoken,agentprov], and attacks exist that hide a cheaper model from such tests [@ghost]. We met the problem directly. One provider served a single model name from at least two backends (38 distinct system fingerprints in our logs), and on 20 October 2026, in the middle of this study, it began serving a newer version of one of our cheap models without notice. Version updates also flip individual answers in ways that no single signal predicts [@nouniv]."));
A.push(P("The two lines of work do not meet. Change detectors report that something moved but not which guarantees it breaks; certified cascades give guarantees but cannot tell when those stop holding; and answers delivered while a guarantee was silently broken stay in use. Throughout the paper an *executor* is a model that produces answers, a *verifier* is a cheap check of an answer, and an answer carries *excess error* when it is wrong although the strongest executor would have been right. We ask three questions. **RQ1:** Can a router over a pool of LLMs carry a valid bound on its excess error relative to the strongest model, and how much does it save? **RQ2:** Does validity require estimating the verifier's blind spot separately for each generator tier? **RQ3:** When a component changes silently, can the guarantee be repaired locally, at a labelling cost proportional to the size of the change?"));
A.push(P("This paper makes four contributions:", { keepNext: true }));
[
  "A **tier-conditional verify-and-escalate certificate** (Section III-B). Each generator tier is paired with a verifier chosen from audited blind-spot rates, and an exact binomial test certifies the delivered answers of the complete pipeline, without assuming that generator and verifier errors are independent.",
  "**Self-healing certificates** (Sections III-C and III-D). Cells record fingerprints of every component they depend on, including the models that verifiers call. Four independent watchers revoke only the affected cells, whose traffic moves to the strongest executor; answers from the undetected window are recalled along the agent's dependency graph; and carry-over recertification labels only the answers that changed. We prove that revocation cannot raise risk and that carry-over is exact (Section III-E).",
  "A **deployable system**: CASCADE is a Python package with an OpenAI-compatible endpoint and a Model Context Protocol server, and it writes every cost term (routing, verification, retries, escalations, probes) to a ledger.",
  "An **evaluation on two providers, a hard benchmark suite and a real substitution** (Section V): frozen test splits opened once, re-implemented literature baselines, 20 random re-splits per method for validity, and, to our knowledge, the first end-to-end handling of an unannounced provider-side model swap, with negative results reported next to positive ones.",
].forEach(t => A.push(BUL(t)));
A.push(P("Section II reviews related work, Section III presents the method and its guarantees, Section IV describes the experimental setup, Section V reports the results and Section VI concludes.", { after: 60 }));

const W1 = [...figure("fig1_architecture.png", "Architecture of CASCADE. The upper row is the serving path; the lower box is the self-healing control plane (labelled N5 in our figures), which certifies cells, watches their dependencies, revokes and recertifies them, and recalls affected answers. Dashed arrows carry state rather than queries.", true, 0.92)];

// =====================================================================================
// Body part B (two columns)
// =====================================================================================
const C = [];
C.push(H1("Related Work"));
C.push(P("We searched Google Scholar, IEEE Xplore, SpringerLink, ScienceDirect, arXiv and Google Patents for work from January 2022 to October 2026 that combines the terms *LLM routing*, *model cascade*, *conformal* or *risk control*, *verifier blind spot*, *model substitution* and *recertification*. About 40 queries were run on 2 October 2026 and repeated on 3 and 16 October. Table I places the closest works side by side."));
C.push(P("**Routers and cascades.** RouteLLM trains a router on preference data to choose between a weak and a strong model [@routellm]; FrugalGPT chains models behind a learned answer scorer [@frugal]; AutoMix lets a small model check itself before escalating [@automix]; mixture-of-thought cascades escalate when sampled answers of the weak model disagree [@mot], an idea rooted in self-consistency [@selfcons]; and semantic agreement among small models serves as a deferral signal for open-ended tasks [@semagree]. These systems report savings of roughly 40% to 75%, but their thresholds are tuned rather than certified, so they cannot say how many errors they add [@survey]."));
C.push(P("**Cascades with guarantees.** Learn-then-test [@ltt] and risk-controlling prediction sets [@rcps,gentle] supply the statistics. RouteNLP calibrates conformal thresholds for a four-tier router and reports violations of up to 8.1% under distribution shift [@routenlp]; RACER puts risk control on top of existing routers [@racer]; Conformal Cascade defers on the size of a calibrated prediction set [@ccascade]; and PriceCheck certifies selective answering with exact tests on label-free checks whose stage-wise rates it multiplies [@pricecheck]. Anytime-valid risk control keeps a bound valid while calibration data grow [@avcrc]. All of these calibrate a fixed system: when a model or a check is replaced, nothing withdraws or renews the guarantee."));
C.push(P("**Verifier reliability.** Rajput *et al.* show that the blind spot of cheap verifiers widens as the checked model gets stronger [@blind], Han bounds cascade reliability under correlated verifier errors [@pcvc], and Feng *et al.* certify evaluations made with imperfect judges [@noisy]. These studies explain why one pooled blind-spot rate is dangerous, yet none turns the observation into a certified routing policy."));
C.push(P("**Model change and provenance.** DISCERN certifies that a single model update does not regress by labelling only inputs on which the old and new model disagree [@discern]; our carry-over recertification uses the same economy for a lattice of routing cells with fall-back and recall. Drift-aware routing adapts to changing traffic with regret bounds rather than error certificates [@drs]. IRIS, single-token fingerprints and AgentProv detect substituted models behind gateways [@iris,onetoken,agentprov], and GhostPrint shows that fingerprints can be spoofed [@ghost]. On the output side, AEX attests who answered but not whether the answer is right [@aex], proof-carrying certificates attach assurance records to pipeline outputs [@pcc], and the authorization closure graph repairs downstream agent steps when an instruction changes [@acg]. No prior system ties a detected change to the guarantees and the delivered answers it affects."));
C.push(...table("Capabilities of the Closest Approaches and CASCADE", [1660, 640, 640, 640, 640, 640], [
  ["Approach", "Error bound", "Per-tier verifier", "Detects change", "Local revoke + recert.", "Recalls answers"],
  ["Learned routers [@routellm,frugal,automix]", "–", "–", "–", "–", "–"],
  ["Certified cascades [@routenlp,racer,ccascade]", "✓", "–", "–", "–", "–"],
  ["Exact tests on checks [@pricecheck]", "✓", "pooled", "–", "–", "–"],
  ["Verifier audits [@blind,pcvc]", "–", "measured", "–", "–", "–"],
  ["Update testing [@discern]", "per update", "–", "–", "partly", "–"],
  ["Drift-aware routing [@drs]", "regret", "–", "partly", "–", "–"],
  ["Substitution detectors [@iris,onetoken,agentprov]", "–", "–", "✓", "–", "–"],
  ["Output attestation [@aex,pcc]", "–", "–", "–", "–", "–"],
  ["**CASCADE (this work)**", "✓", "✓", "✓", "✓", "✓"],
], { size: 13, highlightRow: (i) => i === 9 }));

// ---------------- III. Method
C.push(H1("Method"));
C.push(H2("Overview and Problem Formulation"));
C.push(P("On the serving path of Fig. 1 a pre-filter screens each query, a difficulty estimator scores it, and the router selects the cheapest certified cell. The cell's executor answers, the paired verifier checks the answer, and a rejected answer moves one tier up. A control plane certifies cells, watches what they depend on, and revokes, recertifies and recalls when something changes."));
C.push(P("Let *x* be a query of task family *f* and let the executors *e* ∈ {T1a, T1b, T2a, T3a} be ordered by cost, with T3a, the strongest, as reference. For a routing policy with parameters *λ*, let *â*~λ~(*x*) be the delivered answer, *a*~T3~(*x*) the reference answer and *Y*(*x*, *a*) ∈ {0, 1} the correctness of answer *a*. The excess loss is", { keepNext: true }));
C.push(eq([sub("ℓ", "λ"), M("(x)=1"), br([M("Y"), br([M("x,"), sub("â", "λ"), M("(x)")]), M("=0 ∧ Y"), br([M("x,"), sub("a", "T3"), M("(x)")]), M("=1")])]));
C.push(P("and the guarantee we target (G-rel) is, for every family,", { noIndent: true, keepNext: true }));
C.push(eq([M("P"), br([sub("R", "f"), br([sub("λ̂", "f")]), M("≤ε")]), M("≥1−δ,  "), sub("R", "f"), M("(λ)=E"), br([sub("ℓ", "λ"), M("(x) | x∈f")])]));
C.push(P("A relative bound stays feasible even when the reference itself errs more often than *ε*. A cell *c* = (*f*, *e*, *v*, *b*) joins a family, an executor, a verifier and a difficulty band. If *n*~c~ calibration items pass through a cell and *k*~c~ of them carry excess loss, the exact one-sided binomial p-value is", { noIndent: true, keepNext: true }));
C.push(eq([sub("p", "c"), M("="), new MathSum({ children: [M("C"), br([sub("n", "c"), M(",j")]), sup("ε", "j"), new MathSuperScript({ children: [br([M("1−ε")])], superScript: [sub("n", "c"), M("−j")] })], subScript: [M("j=0")], superScript: [sub("k", "c")] })]));
C.push(P("and the cell is certified when *p*~c~ ≤ *δ*/*F*, a Bonferroni split over the *F* families, which is the same as requiring the one-sided Clopper–Pearson upper bound [@cp] to lie below *ε*.", { noIndent: true }));

C.push(H2("Tier-Conditional Verify-and-Escalate Certificate"));
C.push(P("Candidate policies *λ*~1~ ≺ … ≺ *λ*~m~ are cut points on the difficulty score with one verifier per tier. They are ordered by their mean cost on the training split, from the most to the least expensive, and tested in that order on the calibration split. Fixed-sequence testing [@ltt] keeps the family-wise error at *δ*~f~ = *δ*/*F* and selects", { keepNext: true }));
C.push(eq([sub("λ̂", "f"), M("="), sub("λ", "j*"), M(",  j*=max"), new MathRoundBrackets({ children: [M("j : "), sub("p", "f"), br([sub("λ", "i")]), M("≤"), sub("δ", "f"), M(" ∀i≤j")] })]));
C.push(P("For a generator with base error *p* checked by a verifier with blind spot *β* (the rate at which it accepts wrong answers) and false-reject rate *φ*, accepted answers are wrong at the rate", { noIndent: true, keepNext: true }));
C.push(eq([sub("R", "e,v"), M("="), frac([M("βp")], [M("βp+"), br([M("1−φ")]), br([M("1−p")])])]));
C.push(P("Equation (5) serves only to *choose* each tier's verifier: on a separate audit split we estimate *β* and *φ* per executor with Clopper–Pearson bounds and keep the verifier whose upper bound on *R* stays below *ε* while passing the most correct answers. The certificate never uses (5). It applies the exact test (3) to the delivered answers of the whole route, verify and escalate pipeline, so whatever correlation exists between generator and verifier errors is already inside the counted losses. Compositions that multiply stage-wise rates [@pricecheck] lack this property. Algorithm 1 lists the procedure."));
C.push(...algorithm("CERTIFY (one task family *f*)", [
  "**input:** calibration and audit items of *f*, candidates *λ*~1..m~, *ε*, *δ*~f~",
  "for each tier *e*: estimate *β*~e,v~, *φ*~e,v~ on the audit split",
  "  *v*^*^(*e*) ← verifier with UCB of (5) ≤ *ε* passing most correct answers",
  "for *j* = 1 to *m* (most to least expensive):",
  "  replay route → verify → escalate with *λ*~j~ on calibration items",
  "  *k* ← excess errors; compute *p*~f~(*λ*~j~) by (3)",
  "  if *p*~f~(*λ*~j~) > *δ*~f~ then break; else *λ̂* ← *λ*~j~",
  "if no candidate passed: serve *f* with the strongest executor",
  "record every cell with its epoch and deps(*c*); **return** *λ̂*",
]));

C.push(H2("Self-Healing Certificate"));
C.push(P("**Dependencies.** Each cell stores deps(*c*): the fingerprints of its executor, of its verifier *and of every executor the verifier calls*, of the router, the policy, the prompt templates, the local voting model and the reference executor. A change set *Δ* revokes exactly", { keepNext: true }));
C.push(eq([M("Rev(Δ)="), new MathRoundBrackets({ children: [M("c : deps(c)∩Δ≠∅")] })]));
C.push(P("Recording verifier-called models matters: an agreement check that consults T1a changes whenever T1a changes, even if the cell's own executor stays the same.", { noIndent: true }));
C.push(P("**Watchers.** Four independent detectors can add a component to *Δ*. (i) *Served identity*: every graded calibration answer stores the model identity reported by the provider, and a live call that reports an identity outside that set marks the executor as changed, at no labelling cost. (ii) *Disagreement probes*: probe questions are drawn from stored items on which the deployed models disagree most, and a binomial test on answer flips signals a behavioural change. (iii) *Sequential audit*: sampled live answers are labelled and fed into the e-process"));
C.push(eq([sub("K", "t"), M("="), new MathSubSuperScript({ children: [M("∏")], subScript: [M("i=1")], superScript: [M("t")] }), br([M("1+"), sub("λ", "i"), br([sub("ℓ", "i"), M("−ε")])])]));
C.push(P("with predictable *λ*~i~ ∈ [0, 1/(1−*ε*)), which raises an alarm at *K*~t~ ≥ 1/*α* with false-alarm probability at most *α* by Ville's inequality [@ville]. (iv) *Traffic mix*: every 50 queries the recent difficulty scores of a family are compared with the calibration mix, and a shift counts only if it is significant and larger than a minimum distance. Because the watchers look at different evidence, a provider that disguises a model against probes [@ghost] can still be caught by served identity or by the audit.", { noIndent: true }));
C.push(P("**Fail-safe routing.** Until a revoked cell is recertified, its traffic is answered by the family's reference executor:", { keepNext: true }));
C.push(eq([M("F(c)="), sub("c", "T3"), M(",  "), sub("ℓ", "F(c)"), M("(x)=0")]));
C.push(P("Since the reference has zero excess loss over itself, this choice cannot raise a family's risk (Theorem 3).", { noIndent: true }));
C.push(P("**Carry-over recertification.** Stored calibration items are replayed through the changed component, and *Φ* denotes the items whose delivered answer changes. When answer equality is sound, that is, equal answers imply equal correctness, as for numeric results, option letters and identical programs, the old labels remain exact outside *Φ* and", { keepNext: true }));
C.push(eq([M("k'="), sub("k", "carried"), M("+"), sub("k", "Φ"), M(",  labels needed=|Φ|")]));
C.push(P("reproduces exactly the statistic a full relabelling would give, so the renewed certificate is as valid as a fresh one. DISCERN applies the same economy to one model update [@discern].", { noIndent: true }));

C.push(H2("Answer Certificates and Recall"));
C.push(P("Each delivered answer carries an Ed25519-signed record that holds the hashes of question and answer, the cell and its epoch, the limit, the component fingerprints and the earlier answers it was built on. When a cell is revoked, every answer it issued after the last check that still saw the old component is withdrawn and re-answered by the strongest executor, and the withdrawal follows the agent's dependency graph, so unrelated branches stay valid. Fig. 2 shows the three directions of repair and Algorithm 2 the serving loop."));
C.push(...figure("fig3_selfheal.png", "Life of one cell. A silent change is detected after a delay; new traffic is protected from detection onwards, answers from the undetected window are recalled, and recall follows agent dependencies."));
C.push(...algorithm("SERVE-AND-HEAL (one query *x*)", [
  "pre-filter *x*; if severe, injected or open-ended: answer with T3",
  "*s* ← difficulty(*x*); *c* ← cheapest certified cell for (*f*, *s*)",
  "if *c* is revoked: answer with the reference executor, *F*(*c*) by (8)",
  "*a* ← executor(*c*)(*x*); if verifier(*c*) rejects *a*: escalate one tier",
  "issue a signed answer certificate for *a*; log every cost",
  "after the call: compare the served identity with label provenance",
  "every *N* queries: probes, e-process update, traffic-mix test",
  "on change set *Δ*: revoke Rev(*Δ*) by (6); recall answers of the window",
  "  replay calibration items; label only *Φ*; re-test by (3)",
  "  certified again: new epoch; otherwise keep the fail-safe route",
]));

C.push(H2("Guarantees"));
C.push(P("We assume (A1) that calibration items and the queries served in the same epoch are exchangeable, including the randomness of generation and verification; (A2) that the candidate order comes from the training split and the verifier pairing from the audit split, so neither uses the calibration split; (A3) that deps(*c*) contains every executor and verifier on any escalation path of *c*, every executor a verifier calls, the local voter, the router, the policy, the template and the reference; and (A4) that answers judged equal have equal correctness.", { noIndent: true }));
C.push(P("**Theorem 1 (validity).** Under A1 and A2, the policy *λ̂*~f~ of Algorithm 1 satisfies *P*(*R*~f~(*λ̂*~f~) > *ε*) ≤ *δ*~f~, and the certificates of all *F* families hold jointly with probability at least 1−*δ*. *Proof.* By A1, *k*~j~ ∼ Bin(*n*, *R*~f~(*λ*~j~)); under *H*~j~: *R*~f~(*λ*~j~) > *ε* it is stochastically larger than Bin(*n*, *ε*), so (3) is a valid p-value. Let *j*~0~ be the first index with a true null, fixed before calibration by A2. The procedure certifies a prefix, so certifying any candidate with risk above *ε* requires certifying *j*~0~, which happens with probability at most *δ*~f~; a union bound over families gives the joint claim. ∎ Because *k*~j~ counts delivered errors of the whole pipeline, the proof needs no assumption on how verifier and generator errors relate.", { noIndent: true }));
C.push(P("**Proposition 2 (pooled compositions can fail).** Inserting a pooled blind spot into (5) can certify a policy whose risk exceeds *ε*. For example, with *p* = 0.2, *φ* = 0, a per-tier blind spot of 0.4 and a pooled one of 0.1, (5) gives 0.02/0.82 ≈ 0.024 < 0.05, while the true rate is 0.08/0.88 ≈ 0.091. ∎", { noIndent: true }));
C.push(P("**Theorem 3 (revocation cannot raise risk).** If the certificate of *f* holds, the components in *Δ* change and every cell in Rev(*Δ*) is answered by the reference, then under A1 and A3 the family's risk after the change is at most its risk before. *Proof.* By A3, a non-revoked cell has no changed component on any path, so its loss keeps its distribution; a revoked cell is answered by the reference, whose excess loss is zero by (1). ∎ Writing this proof showed that cells which never escalate did not yet list the reference among their dependencies; the cell builder was corrected.", { noIndent: true }));
C.push(P("**Theorem 4 (carry-over is exact).** Under A1, A2 and A4, and if the new component was not chosen with the calibration split, carrying labels outside *Φ* and labelling *Φ* yields the losses of a full relabelling, so Algorithm 1 gives a certificate for the new epoch with the guarantee of Theorem 1 at a cost of |*Φ*| labels. *Proof.* Outside *Φ* the delivered answers are unchanged and, by A4, so is their correctness; inside *Φ* the labels are fresh. ∎ Over *E* epochs a union bound gives validity 1−*Eδ* at every time outside the undetected window between a change and its detection; that window is what answer recall repairs.", { noIndent: true }));

// ---------------- IV. Experimental setup
C.push(H1("Experimental Setup"));
C.push(P("The study is an experimental evaluation of a working system on public benchmarks (Fig. 3). Every test split was frozen first; graded answers were then collected from every executor of both providers, verifiers were audited, certificates were calibrated, and each method was checked with random re-splits against the baselines. Changes were studied by replaying recorded answers of one model in place of another and then on a real substitution, and each frozen test split was opened once, after its policy was fixed."));
C.push(...figure("fig2_research_design.png", "Research design of the main suite (26,782 answers). The hard suite followed the same steps on provider B (7,785 answers); its frozen test split has not been opened yet. Each frozen test split is created first and opened only once, at the end.", false, 0.85));
C.push(P("**Benchmarks.** The main suite has five public benchmarks with automatic grading: GSM8K [@gsm8k] and MATH-500 [@math500,math] (family *math*), MMLU-Pro [@mmlupro] (*factual*, multiple choice), and HumanEval+ and MBPP+ [@humaneval,mbpp,evalplus] (*code*, graded by hidden tests in an isolated runner). Because today's cheap models solve most of these, we added a hard suite of olympiad-level and graduate-level items: Omni-MATH problems of difficulty six or more [@omnimath], OlympiadBench competition mathematics [@olympiad], the hard subset of SuperGPQA [@supergpqa] and CodeContests problems with up to twelve hidden input–output cases [@alphacode]. Items were split into train, calibration, audit, validation and test sets, and every test split was frozen before any tuning."));
C.push(P("**Executors and verifiers.** Each provider offered four executors from different model families (Table II), so that agreement checks are informative. The free verifiers are the visible unit tests of a coding prompt, SymPy re-computation of every stated arithmetic step, agreement with the answer of T1a or T1b (for code, differential testing of the two programs) and conjunctions of these; a local 3-billion-parameter model on a 4 GB laptop GPU serves as an optional tie-break voter. All 34,567 answers were graded automatically, giving a label matrix from which every policy can be replayed exactly."));
C.push(...table("Experimental Setup", [1250, 1750, 1750], [
  ["Item", "Provider A", "Provider B"],
  ["T1a / T1b (cheap)", "DeepSeek-V4-Flash / MiniMax-M3", "Ministral-8B / Qwen3.7-Flash"],
  ["T2a (mid)", "Grok-4.6", "Mistral-Large-4"],
  ["T3a (strong)", "GPT-6-Astra", "Qwen3.8-Max"],
  ["Graded answers", "11,750 (main suite)", "15,032 (main) + 7,785 (hard)"],
  ["Calibration / validation", "925 / 366", "941 / 373 (hard: " + H.calN + " / " + H.valN + ")"],
  ["Frozen test (families)", "220 of 473 (code, math)", "753 (all three)"],
], { size: 14, note: "Provider A's T2a was unavailable during its test phase, so its test covers code and math, on the 220 items labelled before the substitution of Section V-E. Provider B's T2a became paid-only before the hard suite was labelled, so the hard ladder is T1 → T3." }));
C.push(P("**Baselines.** We compare with the strongest model alone; a learned RouteLLM router at matched cost [@routellm]; certified routing without verification (*D-lite*); a prior-style certified cascade with one pooled blind spot for all tiers; and two baselines re-implemented on the same label matrix: a *RACER-style* router, which certifies the threshold of the RouteLLM score between the cheapest and the strongest model with our exact test [@racer], and *CRC*, which selects the cheapest cut points whose conformal bound (*k*+1)/(*n*+1) is at most *ε*, the expectation guarantee of RouteNLP and Conformal Cascade [@routenlp,ccascade]."));
C.push(P("**Statistics.** The loss is binary, cells are small and the error distribution is unknown, hence the exact test: at *ε* = 5%, *δ* = 10% and a true error of 2.5% it reaches 80% power with about 290 items per cell, whereas Hoeffding's inequality needs about 2,320. Validity is checked by drawing the calibration/validation split 20 times; at *δ* = 10% about two exceedances of *ε* are expected by chance, and an exceedance counts as significant only if the 95% lower confidence bound of the realised excess lies above *ε*. All runs use *ε* = 5% and *δ* = 10%, and every call, including verification, retries, escalations and probes, is priced at the provider's list price in a cost ledger."));

// ---------------- V. Results
C.push(H1("Results and Discussion"));
C.push(H2("Cost and Accuracy against Existing Methods"));
C.push(P("Table III compares the methods on provider A's validation split. CASCADE matched the accuracy of the strongest model at 26% of its cost. The RACER-style router was cheaper again (US$0.81 against 0.98 per 1,000 queries) at 0.3 points lower accuracy, which makes it the strongest competitor. The pooled and CRC variants were cheaper still, but only because their guarantees fail, as Section V-C shows. On the cost–accuracy plane of Fig. 4, CASCADE was 1.4 to 1.6 points more accurate than RouteLLM at equal or lower cost for limits of 1% to 5%; at a 10% limit it was 0.8 points worse."));
C.push(...table("Validation Results, Provider A (n = 366)", [1830, 900, 950, 1070], [
  ["Method", "Accuracy", "Excess error", "US$ / 1k q."],
  ["Strongest only (T3a)", "91.0%", "0.0%", "3.77"],
  ["RouteLLM [@routellm], matched cost", "89.3%", "3.6%", "0.68"],
  ["D-lite (certified routing only)", "89.9%", "2.5%", "2.26"],
  ["Pooled blind spot (prior style)", "88.5%", "4.9%", "0.18"],
  ["CRC [@routenlp,ccascade], re-impl.", "88.5%", "4.9%", "0.17"],
  ["RACER-style [@racer], re-impl.", "90.7%", "2.5%", "0.81"],
  ["**CASCADE**", "**91.0%**", "**2.5%**", "**0.98**"],
], { size: 14, highlightRow: (i) => i === 7 }));
C.push(...figure("fig5_frontier.png", "Cost–accuracy plane on provider A's validation split. Grey: RouteLLM with 0–100% of traffic sent to the cheapest model; blue: CASCADE at five limits ε."));

C.push(H2("Frozen Tests on Two Providers"));
C.push(P("The frozen test splits were opened once, after the policies had been fixed (Table IV). On provider A, CASCADE reached 94.1% accuracy against 94.5% for the strongest model, with 1.4% excess error, at 25% of the cost. On provider B, whose models come from other families, it was slightly *more* accurate than the strongest model (90.6% against 90.4%) at 39% of the cost, with 1.5% excess. All three families were certified on both providers. This answers RQ1: the bound held on unseen data and the cost fell by 75% and 61%. The RACER-style router was cheaper than CASCADE on provider B (US$0.33 against 0.56, with 2.8% excess) but 22% more expensive on provider A. When a learned router separates easy from hard questions well, certifying its threshold can beat verification on cost; the self-healing layer does not depend on how a policy routes and applies unchanged to such a router."));
C.push(...table("Frozen Test Results", [1640, 600, 840, 840, 830], [
  ["Provider / method", "n", "Accuracy", "Excess", "US$ / 1k q."],
  ["A: strongest only", "220", "94.5%", "0.0%", "8.68"],
  ["A: D-lite", "220", "90.0%", "4.5%", "5.69"],
  ["A: CRC (re-impl.)", "220", "91.8%", "3.6%", "0.34"],
  ["A: RACER-style (re-impl.)", "220", "94.1%", "1.4%", "2.63"],
  ["**A: CASCADE**", "220", "**94.1%**", "**1.4%**", "**2.16**"],
  ["B: strongest only", "753", "90.4%", "0.0%", "1.44"],
  ["B: D-lite", "753", "89.0%", "2.4%", "0.67"],
  ["B: pooled blind spot", "753", "88.3%", "5.0%", "0.09"],
  ["B: CRC (re-impl.)", "753", "89.1%", "4.1%", "0.12"],
  ["B: RACER-style (re-impl.)", "753", "90.2%", "2.8%", "0.33"],
  ["**B: CASCADE**", "753", "**90.6%**", "**1.5%**", "**0.56**"],
], { size: 14, highlightRow: (i) => i === 5 || i === 11,
  note: "The pooled baseline is not applicable on provider A's test split: its ladder uses T2a, which has no test labels." }));

C.push(H2("Validity of the Guarantee and the Role of the Verifier"));
C.push(P("Fig. 5 counts, over 20 random re-splits, how often each method's realised excess error exceeded *ε*. CASCADE did so 0 times on provider A and once on provider B, never significantly, within the two exceedances expected at *δ* = 10%. The pooled cascade exceeded the limit in 15 re-splits on each provider, once significantly; CRC in 12 and 16, with three significant violations in total, as expected of a guarantee that holds only on average over calibration sets; and the RACER-style router in 5 and 6, never significantly, its larger held-out excess coming from the absence of a verifier that could catch the cheap model's errors. Fig. 6 shows why one blind spot per verifier is not enough: visible unit tests accepted 82% of T1b's wrong programs but only 5% of T2a's, and agreement with another model let through 33% to 43% of wrong factual answers, depending on the generator. A pooled rate understates the blind spot for some tiers and overstates it for others. This answers RQ2: estimating the blind spot per tier and certifying the pipeline end to end is what keeps the bound valid, confirming on a routing system the concern raised by measurement studies [@blind,pcvc]."));
C.push(...figure("fig7_validity.png", "Re-splits (of 20) in which the realised excess error exceeded ε. Asterisks mark significant violations (95% lower bound above ε); the dashed line marks the count expected by chance at δ = 10%."));
C.push(...figure("fig4_blindspot.png", "Blind spot β of the same verifier on answers from different generator tiers (provider A, audit split)."));

C.push(H2("Hard Benchmarks"));
H.section.forEach(t => C.push(P(t)));
C.push(...table(H.tableCaption, H.tableWidths, H.tableRows, { size: 14, highlightRow: H.highlightRow, note: H.tableNote }));

C.push(H2("Handling Model Changes"));
C.push(P("**Replayed swaps.** We first let each cheap or mid executor silently serve the recorded answers of another. A fixed set of 16 generic probe questions caught none of the four swaps on provider A (p = 0.053 to 1), because competent models answer easy questions alike. Probes drawn from items on which the deployed models disagree caught all four (p ≤ 0.0014) and every swap on provider B (p ≤ 10^−19^). Carry-over recertification needed 208 to 245 new labels instead of 924, 73% to 77% fewer."));
C.push(P("**A real substitution.** On 20 October 2026 provider A began to report a newer version identifier for requests addressed to T1a. The served-identity watcher flagged the change on its first live check, and seven of ten cells were revoked (Fig. 7a): the three T1a cells, the three T1b cells and one T2a cell, the last four because their verifiers consult T1a. Before the verifier-call dependency existed, the T1b cells had survived this very swap, an unsafe under-revocation that only the real event exposed. The new version was a mild upgrade (89.8% to 91.6% on 924 calibration items, with 16 answers turning wrong and 32 turning right), and recertification labelled only the 157 changed answers, 83% fewer than a full recalibration. Table VI and Fig. 7b give the serving results. This answers RQ3: the change was found without labels, the repair stayed local, and its cost followed the number of answers that changed."));
C.push(...table("Serving after the Real Substitution (Provider A)", [1720, 830, 830, 690, 680], [
  ["Serving mode", "Excess (val.)", "Excess (test)", "US$/1k (val.)", "US$/1k (test)"],
  ["Before the swap", "2.46%", "1.36%", "0.98", "2.16"],
  ["Static certificate (unaware)", "0.55%", "1.06%", "1.35", "2.57"],
  ["Fail-safe while revoked", "0.00%", "0.00%", "4.65", "12.16"],
  ["**After carry-over recert.**", "**0.82%**", "**1.06%**", "**1.33**", "**2.39**"],
], { size: 14, highlightRow: (i) => i === 4, note: "Validation n = 366; test n = 473 after the swap and 220 before it." }));
C.push(...figure("fig8_real_swap.png", "Real substitution. (a) Cells revoked directly and through verifier dependencies. (b) Excess error and cost on the frozen test for four serving modes (N5: the self-healing layer)."));
C.push(P("**Recall.** In a 3,000-query stream with a swap at query 1,000, probes every 200 queries and 30% of queries built on earlier answers, every wrong answer caused by the T1a and T1b swaps was recalled and corrected (3 of 3). For the T2a swaps, following cells and the dependency graph recalled 79 answers instead of the 200 recalled by withdrawing the whole window, at US$0.35 to 0.75 per event. Probing every 50 queries let at most one wrong answer escape per event; probing every 800 let 14 to 21 escape."));

C.push(H2("Multi-Turn Handoffs"));
C.push(P("Per-turn certificates treat each query of a conversation as independent, yet a router that switches models mid-conversation hands one model's history to another. On 150 CoQA conversations of six turns each [@coqa] on provider B, we measured how often a handoff spoils an answer that the receiving model gets right with its own history. The rate ranged from 0.7% to 5.3% across the six ordered pairs (Wilson 95% upper bounds up to 10.2%), and was 2.0% for moves to a cheaper model and 3.3% for moves to a more expensive one (450 handoffs each). Handoff drift is therefore of the same order as the 5% limit, and a session-level certificate has to budget for it; CASCADE's session controller takes these measured rates as input."));

C.push(H2("Ablation Study"));
C.push(P("Each component sits behind a switch and is kept only if it shows a measured gain (Table VII). Two proposed components were removed because they did not: a value-weighted split of *δ* and a priority scheduler for recertification."));
C.push(...table("Ablation: Each Component Off and On", [1580, 1520, 1650], [
  ["Component", "Off → on", "Measured effect"],
  ["Verify-and-escalate, per-tier pairing", "D-lite → CASCADE", "US$2.26 → 0.98 per 1k; 89.9% → 91.0%"],
  ["Per-tier vs pooled blind spot", "pooled → per tier", "15 → 0 of 20 re-splits over ε"],
  ["Local tie-break voter", "off → on", "US$1.30 → 0.99 per 1k"],
  ["Disagreement probes", "generic → disagreement", "swaps caught 0/4 → 4/4"],
  ["Carry-over recertification", "full → changed only", "73–83% fewer labels"],
  ["Answer recall + dependency graph", "window → cell + graph", "200 → 79 recalls"],
  ["Traffic-mix watcher (simulated)", "off → on", "6.8 → 0.2 windows over ε, 0 labels"],
  ["Value-weighted δ (removed)", "equal → weighted", "US$0.975 → 0.993; no gain"],
], { size: 13 }));

C.push(H2("Negative Results and Threats to Validity"));
C.push(P("Protection has a price. Because the real substitution happened to be an upgrade, the unaware static certificate stayed within its limit, while CASCADE's fail-safe routing cost 4.7 times more on validation until recertification finished; CASCADE cannot know the direction of a change before measuring it and pays for that uncertainty with cost rather than errors. The opposite case also occurred: on provider B, replacing T1b with T1a pushed the static certificate to 6.4% excess, above the limit; a cheaper variant that moves revoked traffic only one tier up stayed at 6.4%, and only recertification restored the bound (1.1%). Keeping a cell without new labels through reserved slack saved no family after the real swap, because the new version rewrote most code answers in forms that are not provably equivalent, and generic probes caught no swap at all. " + H.negative));
C.push(P("The main-suite benchmarks are public and of moderate difficulty, which motivated the hard suite; with 366 to 753 evaluation items, accuracy differences of one or two points are within noise; provider A's test covers two families on a non-random subset; and the real substitution is a single event. Latency was not measured cleanly because all runs shared rate-limited keys. An adversary that disguises a weaker model against every detector can still be caught by the labelled audit, but only after a detection delay that the guarantee has to absorb."));

// ---------------- VI. Conclusion
C.push(H1("Conclusion"));
C.push(P("CASCADE routes queries across a pool of language models under an error bound that repairs itself when the system around it changes. On two independent providers the bound held on frozen tests, with 1.4% and 1.5% excess error against a 5% limit, while cost fell by 75% and 61% compared with always using the strongest model. " + H.conclusionClause + " Estimating the verifier's blind spot per generator tier was necessary for validity: a pooled estimate exceeded the limit in 15 of 20 re-splits, CASCADE in at most one. When a provider silently substituted a model, CASCADE detected the change from the served identity, revoked exactly the seven dependent cells, four of them reachable only through their verifiers, and recertified them with 83% fewer labels. Learned routers save money without a bound, certified cascades bound a fixed system, and substitution detectors find changes without consequence; CASCADE joins these into one guarantee that is tier-aware, watched, locally revocable, cheaply renewable and linked to the answers already delivered."));
C.push(P("Open-ended tasks need a sound answer-equality test before carry-over can be exact, the session certificate and certified answer brevity still have to be evaluated end to end on real conversations, and the false-alarm rate of disagreement probes over long deployments remains to be measured. Further work will add first-party providers and human-graded audits, share revocation signals between deployments, and adapt each cell's reserved slack to how often its provider changes models."));

// ---------------- Back matter
C.push(H1("Acknowledgment", false));
C.push(P("The authors thank {{[faculty guide / HoD / HoS names]}} of the School of Computer Science and Engineering, Lovely Professional University, for guidance, and the teammates who contributed API credits for the second provider."));
// IEEE asks for disclosure of AI-generated content in the acknowledgments section.
C.push(P("{{The authors used an AI assistant (Claude, Anthropic) to help implement and test the software and to draft and edit parts of this manuscript. All design decisions, experiments, numbers and claims were checked by the authors against the recorded run logs, and the authors take full responsibility for the content. [Authors: confirm this statement against the venue's AI policy before submission.]}}"));
C.push(H1("Data and Code Availability", false));
C.push(P("The label matrices, run reports and source code will be released after the associated patent application has been filed."));
C.push(H1("References", false));

// =====================================================================================
// Assemble: front (1 col) -> A (2 col) -> Fig. 1 (1 col) -> C (2 col) + references
// =====================================================================================
const margins = { top: PAGE.top, bottom: PAGE.bottom, left: PAGE.side, right: PAGE.side, header: 500, footer: 600 };
const pageProps = (cols, type) => ({ page: { size: { width: PAGE.w, height: PAGE.h }, margin: margins },
  column: cols === 2 ? { count: 2, space: GAP, equalWidth: true } : { count: 1 }, ...(type ? { type } : {}) });
const footer = new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [
  new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16 })] })] });

const refs = referenceList();
const doc = new Document({
  creator: "Polasani Varshith Rao", title: "Self-Healing Risk Certificates for Cost-Efficient LLM Routing",
  styles: { default: { document: { run: { font: FONT, size: 20 } } } },
  sections: [
    { properties: pageProps(1), footers: { default: footer }, children: front },
    { properties: pageProps(2, SectionType.CONTINUOUS), children: A },
    { properties: pageProps(1, SectionType.CONTINUOUS), children: W1 },
    { properties: pageProps(2, SectionType.CONTINUOUS), children: [...C, ...refs] },
  ],
});
Packer.toBuffer(doc).then(buf => {
  fs.writeFileSync(OUT, buf);
  const words = ABS.split(/\s+/).length;
  console.log("wrote", OUT, "| abstract words:", words, "| references:", L.order.length);
});
