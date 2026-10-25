// CASCADE research paper v1 (2026-10-25). Structure follows the PROJECT-O-RESEARCH workshop deck:
// title -> abstract (problem, prior work, proposal; 200-250 words) -> introduction (opening, background,
// definitions, gap, research questions, importance, contributions, subtopics) -> literature survey
// (search strategy, organisation, critical evaluation, survey table, gaps, summary) -> research
// methodology (design flowchart, algorithms, data collection, equations, statistical techniques and
// their justification) -> results and discussions (tables + graphs vs existing methods) -> conclusion
// (findings, significance, comparison with the survey, limitations/future work) -> references.
// Every number comes from docs/24_MEASURED_RESULTS.md and the run reports under runs/.
const fs = require("fs");
const path = require("path");
const L = require("./lib.js");
const { D, FONT, PAGE, TEXT_W, COL_W, GAP, P, BUL, H1, H2, figure, table, eq, M, algorithm, referenceList, runs } = L;
const { Document, Packer, Paragraph, TextRun, AlignmentType, SectionType, Header, Footer, PageNumber,
  MathSubScript, MathSuperScript, MathSubSuperScript, MathFraction, MathSum, MathRoundBrackets } = D;

const OUT = process.argv[2] || path.join(__dirname, "CASCADE_Research_Paper_v2.docx");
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
front.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 }, children: runs(
  "ravindarraodevarneni@gmail.com, {{[co-author e-mail]}}", { size: 18 }) }));

// =====================================================================================
// Body (two columns)
// =====================================================================================
const A = [];   // part before the wide Fig. 1
const ABS = "Large language model (LLM) services increasingly send each query to one of several models whose prices differ by more than an order of magnitude. The routers and cascades that make this choice either state no bound on the errors they add or compute a bound once and assume that nothing changes, yet providers replace models behind unchanged names, verifiers are swapped and traffic drifts. Prior work offers learned routers, conformal cascades with one-time guarantees, measurements of verifier blind spots and detectors of model substitution, but does not connect change detection to the guarantee. This paper presents CASCADE, an orchestration layer that certifies, for each task family, that the excess error of its answers over the strongest model stays below a set limit with chosen confidence. The certificate is an exact binomial test over a verify-and-escalate pipeline whose verifier is paired with each generator tier. It is divided into cells that record every component they rely on, including the models a verifier calls. When a watcher detects a change, only the dependent cells are revoked, their traffic goes to the strongest model, and they are recertified by labelling only the answers that changed. On five public benchmarks and two providers (26,782 graded answers), CASCADE stayed within its 5% limit on frozen tests while costing 75% and 61% less than the strongest model. When a provider silently replaced a model during the study, CASCADE detected it, revoked exactly the seven dependent cells and recertified them with 83% fewer labels than full recalibration.";
A.push(new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 100, line: 230 }, children: [
  new TextRun({ text: "Abstract—", font: FONT, size: 18, bold: true, italics: true }), ...runs(ABS, { size: 18, bold: true })] }));
A.push(new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 120, line: 230 }, children: [
  new TextRun({ text: "Index Terms—", font: FONT, size: 18, bold: true, italics: true }),
  ...runs("large language models, model routing, model cascades, conformal risk control, distribution-free guarantees, model substitution, recertification, verifier blind spots.", { size: 18, bold: true })] }));

// ---------------- I. Introduction
A.push(H1("Introduction"));
A.push(P("Choosing which language model should answer a question has become an economic decision as much as a technical one. In the first of the two providers studied here, answering 1,000 benchmark questions with the strongest available model cost US$3.77, while the cheapest model answered the same questions for US$0.13 and was wrong only slightly more often. A system that sends each query to the cheapest model that is good enough can therefore save most of the bill, and many such *routers* and *cascades* have been proposed [@routellm,frugal,automix,survey]."));
A.push(P("The difficulty is trust. A router that saves money by occasionally choosing a weaker model also occasionally delivers a worse answer, and the people relying on it need to know how often. Recent work answers this with distribution-free risk control: thresholds are calibrated on graded examples so that the added error stays below a user-chosen level with high probability [@racer,ccascade,pricecheck,routenlp]. These guarantees, however, are computed once. They hold only while the models, the verifiers and the incoming questions stay as they were during calibration."));
A.push(P("That assumption is fragile in current practice. Model providers and gateways update or replace models while keeping the same name, and several groups have built black-box tests to detect such substitution [@iris,onetoken,agentprov]; others have shown that a provider can disguise a weaker model against these tests [@ghost]. We observed the problem directly. Our first provider served one model name from at least two backends (38 distinct system fingerprints in our logs), and on 20 October 2026, in the middle of this study, it began serving a newer version of one of our cheap models without notice. Version updates also change individual answers in ways that no single signal predicts [@nouniv]."));
A.push(P("We use the following terms. An *executor* is a model or tool that produces an answer; executors are ordered in *tiers* by cost. A *verifier* is an inexpensive check of an answer, such as agreement with a second model or execution of visible unit tests. The verifier's *blind spot* *β* is the probability that it accepts a wrong answer. The *excess error* of a delivered answer is 1 when the answer is wrong although the strongest executor would have been right. A *certificate* is a statistical statement that the excess error rate of a family of questions is at most *ε* with confidence 1−*δ*, and a *cell* is the smallest unit that carries such a certificate."));
A.push(P("The gap this paper addresses is the missing link between change and guarantee. Detectors report that something changed but do not say which guarantees are affected; certified cascades provide guarantees but do not notice when they stop holding; and once a change is finally noticed, the answers already delivered under the broken guarantee stay in use. We therefore ask three research questions. **RQ1:** Can a router over a pool of LLMs carry a statistically valid bound on excess error relative to the strongest model, and how much does it save? **RQ2:** Does it matter for validity that the verifier's blind spot is estimated separately for each generator tier? **RQ3:** When a component changes silently, can the guarantee be repaired locally, at a labelling cost proportional to the size of the change?"));
A.push(P("The question matters beyond cost. Organisations in regulated sectors increasingly have to show how the quality of machine-generated answers is controlled, and agents now chain answers so that one faulty step contaminates later ones [@acg]. A guarantee that can be checked, withdrawn and repaired is a prerequisite for that kind of accountability."));
A.push(P("This paper makes five contributions:", { keepNext: true }));
[
  "A **tier-conditional verify-and-escalate certificate**: the verifier is paired with each generator tier from audited blind-spot rates, and the certificate is an exact binomial test over the complete route, verify and escalate pipeline, with no independence assumption between generator and verifier errors.",
  "A **self-healing certificate**: each cell records fingerprints of every component it depends on, including the models its verifier calls; independent watchers (served identity, disagreement probes, a sequential audit and a traffic-mix test) revoke only dependent cells, whose traffic falls back to the strongest executor and which are recertified by labelling only changed answers.",
  "**Answer-level certificates** that are signed, can be withdrawn for the window in which a cell was silently untrustworthy, and propagate withdrawal through the answers an agent built on them.",
  "**Proofs** that the certificate is valid without independence assumptions, that revocation with the reference fail-safe cannot raise risk, and that carry-over recertification is exact (Appendix).",
  "An evaluation on two providers and 26,782 graded answers against re-implemented baselines from the literature, a frozen test split opened once, and the first end-to-end handling of a real, unannounced provider-side model substitution that we are aware of, with negative results reported.",
].forEach(t => A.push(BUL(t)));
A.push(P("The rest of the paper is organised as follows. Section II surveys related work and identifies the gaps. Section III describes the research design, the certificate, the self-healing mechanism, the data and the statistical methods. Section IV reports and discusses the results against existing methods, and Section V concludes with limitations and future work. Fig. 1 gives an overview of the system.", { after: 60 }));

// ---------------- Fig. 1 (wide)
const W1 = [...figure("fig1_architecture.png", "Architecture of CASCADE. The upper row is the serving path; the lower box is the self-healing control plane that certifies cells, watches their dependencies, revokes and recertifies them, and recalls affected answers. Dashed arrows carry state rather than queries.", true)];

// ---------------- II. Literature survey
const B = [];
B.push(H1("Literature Survey"));
B.push(H2("Search Strategy"));
B.push(P("We searched Google Scholar, IEEE Xplore, SpringerLink, ScienceDirect, ResearchGate and arXiv, together with Google Patents and public code repositories, for work published between January 2022 and October 2026. Query strings combined the terms *LLM routing*, *model cascade*, *conformal* or *risk control*, *verifier* or *blind spot*, *model update* or *model substitution*, *recertification* and *provenance*. About 40 queries were run on 2 October 2026 and repeated on 3 and 16 October to catch new preprints. Works were kept if they (i) choose between models or decide when to escalate, (ii) give a statistical guarantee for LLM outputs, (iii) study verifier reliability, or (iv) detect or respond to model change. Every work cited here was read at least at the level of its abstract, and the bibliographic details of all preprints were checked against the arXiv records."));
B.push(H2("Organisation and Critical Evaluation"));
B.push(P("**Cost-aware routing and cascades.** RouteLLM learns from preference data to send a query to a weak or a strong model [@routellm]. FrugalGPT chains models with a learned answer scorer [@frugal], AutoMix lets a small model verify itself before escalating [@automix], and mixture-of-thought cascades escalate when a weak model's sampled answers disagree [@mot], building on self-consistency [@selfcons]. Semantic agreement among small models [@semagree] and short debates among cheap agents [@cdebate] are also used as deferral signals. These methods save between roughly 40% and 75% of cost on their benchmarks, but their thresholds are tuned and they make no statement about how many errors they add. A recent survey organises this area [@survey]."));
B.push(P("**Cascades with statistical guarantees.** Learn-then-test [@ltt] and risk-controlling prediction sets [@rcps,gentle] provide the statistical tools. RouteNLP applies conformal thresholds to a four-tier router [@routenlp], RACER adds risk control on top of existing routers [@racer], Conformal Cascade defers according to the size of a calibrated prediction set [@ccascade], and PriceCheck certifies selective answering with exact binomial tests on label-free checks [@pricecheck]. Related designs appear in safety monitoring [@ctd], telecom question answering [@ece], device-edge routing [@cr2] and LLM judging [@toe]. All of them calibrate once; when a model or check changes, the guarantee is neither withdrawn nor renewed. RouteNLP reports violations of up to 8.1% under shift [@routenlp], which illustrates the risk. Anytime-valid risk control [@avcrc] keeps a bound valid as calibration data grow, but does not handle replaced components."));
B.push(P("**Verifier reliability.** Rajput *et al.* show that the blind spot of cheap verifiers grows with the strength of the model being checked, so a dashboard can report 3% error while the true error is far higher [@blind]. Han models correlated verifier errors and derives a ceiling on cascade reliability [@pcvc], and Feng *et al.* certify evaluation results with imperfect judges [@noisy]. These works explain why a single pooled blind-spot rate is dangerous but do not turn the observation into a certified routing policy."));
B.push(P("**Model change and substitution.** DISCERN certifies that one model update does not regress by labelling only the inputs on which old and new models disagree [@discern]; our carry-over recertification uses the same economy but applies it to a lattice of routing cells with fall-back and recall. Drift-aware routing adapts to changing traffic and models with regret bounds rather than error certificates [@drs]. IRIS, single-token fingerprinting and AgentProv detect substituted models behind gateways [@iris,onetoken,agentprov], and GhostPrint shows that such fingerprints can be spoofed [@ghost]."));
B.push(P("**Provenance and certificates for outputs.** AEX signs a binding between a request and its output and explicitly does not certify correctness [@aex]; proof-carrying certificates attach formally checked assurance cards to pipeline responses [@pcc]; the authorization closure graph invalidates downstream agent steps when an instruction changes [@acg]; and vCache bounds the error of reused cached answers [@vcache]. None of them ties output records to a statistical error bound that can be revoked. Table I summarises the most relevant works in the format of a structured survey."));

const W2 = [...table("Literature Survey: Inspiration, Techniques and Research Gaps", [900, 1150, 520, 1700, 1850, 1700, 2150], [
  ["Literature survey", "Inspiration", "Year", "Research gap found", "Techniques used", "Methodology", "Analysis / future scope"],
  ["RouteLLM [@routellm]", "Preference-trained routers", "2024", "Two models only; no error bound", "BERT / matrix-factorisation router", "Threshold on router score", "Used as our learned-router baseline"],
  ["FrugalGPT [@frugal], AutoMix [@automix]", "LLM cascades", "2023", "Tuned thresholds; no guarantee", "Answer scorer; self-verification, POMDP", "Escalate when score is low", "Needs a statistical stopping rule"],
  ["MoT cascades [@mot]", "Self-consistency [@selfcons]", "2023", "Single weak model; thresholds tuned", "Vote over sampled CoT/PoT answers", "Escalate on disagreement", "Agreement is a cheap verifier, not a bound"],
  ["RouteNLP [@routenlp]", "Conformal risk control", "2026", "Calibrate once; up to 8.1% violation under shift", "DistilBERT difficulty head + CRC", "4 tiers, 500 calibration items", "Needs change detection and recalibration"],
  ["RACER [@racer]", "Learn-then-test [@ltt]", "2026", "No revocation after model change", "Risk control over nested model sets", "Calibrate thresholds on a held-out set", "Static baseline for guarantees"],
  ["Conformal Cascade [@ccascade]", "Prediction sets [@gentle]", "2026", "Multiple choice only; no verifier", "Set size as deferral rule", "Per-tier conformal calibration", "Open-ended tasks and verifiers left open"],
  ["PriceCheck [@pricecheck]", "Exact binomial certification", "2026", "Pooled check leak; assumes stage independence", "Label-free checks with prices", "Bonferroni over cascaded checks", "Tier-conditional pairing not studied"],
  ["Cheap Verifiers [@blind]", "Verifier audits", "2026", "No fix proposed", "Blind-spot measurement", "Students of rising strength", "Motivates per-tier blind spots (our RQ2)"],
  ["DISCERN [@discern]", "No-regression testing", "2026", "One model pair; no routing or recall", "Disagreement-only labelling", "Anytime-valid test per update", "Extend to cells, fall-back and recall"],
  ["DRS [@drs]", "Bandit routing", "2026", "Regret, not risk; forgets old evidence", "Shadow audits, sliding window", "Online adaptation", "Pair adaptation with certificates"],
  ["IRIS [@iris], AgentProv [@agentprov]", "Gateway auditing", "2026", "Detection has no consequence", "Black-box probes, policy probes", "Hypothesis tests on outputs", "Couple detection to revocation"],
  ["GhostPrint [@ghost]", "Fingerprint attacks", "2026", "Spoofable fingerprints", "Fine-tuned imitation", "Attack evaluation", "Use several independent watchers"],
  ["AEX [@aex]", "Output attestation", "2026", "Signs who answered, not correctness", "Request/output commitments", "Multi-hop provenance", "Attach statistical status to records"],
], { size: 13, leftAll: true })];

const C = [];
C.push(H2("Gaps and Contradictions"));
C.push(P("Three tensions run through the literature. First, certified cascades treat the verifier as a fixed component with one error rate, while measurement studies find that its blind spot depends strongly on the generator being checked [@blind,pcvc]; a guarantee built on a pooled rate can therefore be invalid even before anything changes. Second, guarantees assume that calibration and deployment data are exchangeable, while substitution studies show that the deployed model may not be the calibrated one [@iris,ghost] and that updates change individual answers unpredictably [@nouniv]. Third, detection, guarantees and output provenance are studied by separate communities, so no system connects a detected change to the guarantees and the delivered answers it affects. Table II makes the gap explicit."));
C.push(...table("Capabilities of Existing Approaches and CASCADE", [1530, 640, 640, 640, 640, 640], [
  ["Approach", "Error bound", "Per-tier verifier", "Detects change", "Local revoke + recert", "Recalls answers"],
  ["Learned routers [@routellm,frugal]", "–", "–", "–", "–", "–"],
  ["Certified cascades [@racer,ccascade,pricecheck]", "✓", "–", "–", "–", "–"],
  ["Update testing [@discern]", "per update", "–", "–", "partly", "–"],
  ["Drift-aware routing [@drs]", "regret", "–", "partly", "–", "–"],
  ["Substitution detectors [@iris,agentprov]", "–", "–", "✓", "–", "–"],
  ["Output attestation [@aex,pcc]", "–", "–", "–", "–", "–"],
  ["**CASCADE (this work)**", "✓", "✓", "✓", "✓", "✓"],
], { size: 14, highlightRow: (i) => i === 7 }));
C.push(H2("Summary"));
C.push(P("Cost-aware routing is mature, and distribution-free tools to bound its errors exist. What is missing is a guarantee that (a) accounts for the verifier's tier-dependent blind spot, (b) notices when any component it relies on changes, (c) protects new traffic and repairs past answers when that happens, and (d) renews itself cheaply. Section III describes how CASCADE provides these four properties."));

// ---------------- III. Research methodology
C.push(H1("Research Methodology"));
C.push(H2("Research Design"));
C.push(P("The study is an experimental evaluation of a working system on public benchmarks. Fig. 2 shows the design. The test split of every benchmark was frozen before any tuning; graded answers were then collected from every executor of two independent providers; verifiers were audited; certificates were calibrated; and the method was validated with random re-splits and compared against baselines. Changes were studied first by replaying recorded answers of one model in place of another and then on a real substitution. The frozen test split was opened once, after the serving policy had been fixed."));
C.push(...figure("fig2_research_design.png", "Research design. The frozen test split is created first and opened only once, at the end."));
C.push(H2("Problem Formulation"));
C.push(P("Let *x* be a query of task family *f*, *e* ∈ {T1a, T1b, T2a, T3a} an executor and T3a the strongest. For a routing policy with parameters *λ*, let *â*~λ~(*x*) be the delivered answer and *a*~T3~(*x*) the strongest executor's answer. With *Y*(*x*, *a*) ∈ {0, 1} the correctness of answer *a*, the excess loss is", { keepNext: true }));
C.push(eq([sub("ℓ", "λ"), M("(x)=1"), br([M("Y"), br([M("x,"), sub("â", "λ"), M("(x)")]), M("=0 ∧ Y"), br([M("x,"), sub("a", "T3"), M("(x)")]), M("=1")])]));
C.push(P("and the target guarantee (G-rel) for every family *f* is", { noIndent: true, keepNext: true }));
C.push(eq([M("P"), br([sub("R", "f"), br([sub("λ̂", "f")]), M("≤ε")]), M("≥1−δ,  "), sub("R", "f"), M("(λ)=E"), br([sub("ℓ", "λ"), M("(x) | x∈f")])]));
C.push(P("Relative rather than absolute error keeps the guarantee feasible when the strongest model itself errs more than *ε*. A cell *c* = (*f*, *e*, *v*, *b*) is a family, executor, verifier and difficulty band; Table III lists the notation. For a cell with *n*~c~ calibration items delivered through it, of which *k*~c~ carry excess loss, the exact one-sided binomial p-value is", { noIndent: true, keepNext: true }));
C.push(eq([sub("p", "c"), M("="), new MathSum({ children: [M("C"), br([sub("n", "c"), M(",j")]), sup("ε", "j"), new MathSuperScript({ children: [br([M("1−ε")])], superScript: [sub("n", "c"), M("−j")] })], subScript: [M("j=0")], superScript: [sub("k", "c")] })]));
C.push(P("and the cell is certified when *p*~c~ ≤ *δ*/*F*, a Bonferroni split across the *F* families. This test is equivalent to requiring the one-sided Clopper–Pearson upper bound [@cp] on the cell's risk to lie below *ε*.", { noIndent: true }));
C.push(...table("Notation", [1050, 3700], [
  ["Symbol", "Meaning"],
  ["*f*, *e*, *v*, *b*", "task family, executor, verifier, difficulty band"],
  ["*c*, deps(*c*)", "cell and the set of component fingerprints it relies on"],
  ["*ε*, *δ*", "excess-error limit (5%) and failure probability (10%)"],
  ["*n*~c~, *k*~c~", "calibration items in a cell and their excess errors"],
  ["*β*~e,v~, *φ*~e,v~", "blind spot and false-reject rate of *v* on tier *e*"],
  ["*λ*~1~ ≺ … ≺ *λ*~m~", "candidate policies, most to least expensive"],
  ["*Φ*, *r*", "set of changed answers after a change; reserved slack"],
], { size: 14 }));

C.push(H2("Tier-Conditional Verify-and-Escalate Certificate"));
C.push(P("Candidate policies *λ*~1~ ≺ … ≺ *λ*~m~ (cut points on the difficulty score, one verifier per tier) are ordered by mean cost on the training split, from the most to the least expensive, and tested in that order on the calibration split. Fixed-sequence testing [@ltt] keeps the family-wise error at *δ*~f~ = *δ*/*F* and selects", { keepNext: true }));
C.push(eq([sub("λ̂", "f"), M("="), sub("λ", "j*"), M(",  j*=max"), new MathRoundBrackets({ children: [M("j : "), sub("p", "f"), br([sub("λ", "i")]), M("≤"), sub("δ", "f"), M(" ∀i≤j")] })]));
C.push(P("For a generator of base error *p* checked by a verifier with blind spot *β* and false-reject rate *φ*, the error rate of accepted answers is", { noIndent: true, keepNext: true }));
C.push(eq([sub("R", "e,v"), M("="), frac([M("βp")], [M("βp+"), br([M("1−φ")]), br([M("1−p")])])]));
C.push(P("Equation (5) is used only to *choose* the verifier of each tier: on a separate audit split we estimate *β* and *φ* per executor with Clopper–Pearson bounds and keep, for each tier, the verifier with the upper bound of *R* below *ε* that passes most correct answers. The certificate itself does not use (5). It is the exact test (3) applied to the delivered answers of the whole route, verify and escalate pipeline, so it needs no assumption that generator and verifier errors are independent. This distinguishes it from compositions that multiply stage-wise rates [@pricecheck]. Algorithm 1 summarises the procedure."));
C.push(...algorithm("CERTIFY (one task family *f*)", [
  "**input:** calibration and audit items of *f*, candidates *λ*~1..m~, *ε*, *δ*~f~",
  "for each tier *e*: estimate *β*~e,v~, *φ*~e,v~ on the audit split",
  "  *v**(*e*) ← verifier with UCB of (5) ≤ *ε* passing most correct answers",
  "for *j* = 1 to *m* (most to least expensive):",
  "  replay route → verify → escalate with *λ*~j~ on calibration items",
  "  *k* ← count of excess errors; compute *p*~f~(*λ*~j~) by (3)",
  "  if *p*~f~(*λ*~j~) > *δ*~f~ then break",
  "  *λ̂* ← *λ*~j~",
  "if no candidate passed: serve *f* with the strongest executor",
  "record each cell with its epoch and deps(*c*); **return** *λ̂*",
]));

C.push(H2("Self-Healing Certificate"));
C.push(P("**Dependencies.** Every cell stores deps(*c*): fingerprints of its executor, of its verifier *and of every executor the verifier calls*, of the router, the policy, the prompt templates and the local voting model. A change set *Δ* of components revokes exactly", { keepNext: true }));
C.push(eq([M("Rev(Δ)="), new MathRoundBrackets({ children: [M("c : deps(c)∩Δ≠∅")] })]));
C.push(P("Tracking verifier-called models matters: an agreement check that consults T1a changes whenever T1a changes, even if the cell's own executor does not.", { noIndent: true }));
C.push(P("**Watchers.** Four independent detectors can add a component to *Δ*. (i) *Served identity*: every graded calibration answer stores the model identity reported by the provider; after a live call, an identity outside that set marks the executor as changed, at no labelling cost. (ii) *Disagreement probes*: probe questions are drawn from stored items on which the deployed models disagree most, and a binomial test on answer flips signals behavioural change. (iii) *Sequential audit*: sampled live answers are labelled and fed to the e-process"));
C.push(eq([sub("K", "t"), M("="), new MathSubSuperScript({ children: [M("∏")], subScript: [M("i=1")], superScript: [M("t")] }), br([M("1+"), sub("λ", "i"), br([sub("ℓ", "i"), M("−ε")])])]));
C.push(P("with predictable *λ*~i~ ∈ [0, 1/(1−*ε*)); an alarm at *K*~t~ ≥ 1/*α* has false-alarm probability at most *α* by Ville's inequality [@ville]. (iv) *Traffic mix*: every 50 queries the recent difficulty scores of a family are compared with the calibration mix, and a shift counts only if it is both statistically significant and larger than a minimum distance. Because the detectors are independent, a provider that disguises its model against probes [@ghost] can still be caught by served identity or by the audit.", { noIndent: true }));
C.push(P("**Fail-safe routing.** Traffic of a revoked cell is answered by the reference executor of its family until the cell is recertified:", { keepNext: true }));
C.push(eq([M("F(c)="), sub("c", "T3"), M(",  "), sub("ℓ", "F(c)"), M("(x)=0")]));
C.push(P("Because the excess loss (1) of the reference over itself is zero, this choice provably cannot raise a family's risk (Theorem 3 in the Appendix). A cheaper variant that moves revoked traffic only *one tier up* was also evaluated in the swap studies; it has no such guarantee, and Section IV-F reports a case where it failed.", { noIndent: true }));
C.push(P("**Carry-over recertification.** Stored calibration items are replayed through the changed component. Let *Φ* be the items whose delivered answer changes. If the answer-equality test is sound (equal answers imply equal correctness, as for numeric, option and identical-program answers), the old labels remain exact outside *Φ*, and", { keepNext: true }));
C.push(eq([M("k'="), sub("k", "carried"), M("+"), sub("k", "Φ"), M(",  labels needed=|Φ|")]));
C.push(P("gives exactly the statistic that a full relabelling would give; the new certificate is therefore as valid as a fresh one. DISCERN uses the same economy for a single model update [@discern]. *Reserved slack* goes one step further: if certification is required to pass with *r* extra errors, a later change with |*Φ*| = *d* ≤ *r* changed answers keeps the cell certified without any labels, because", { noIndent: true, keepNext: true }));
C.push(eq([M("G"), br([M("k+d")]), M("≤G"), br([M("k+r")]), M("≤"), sub("δ", "f")]));
C.push(P("where *G*(*m*) = *P*(Bin(*n*, *ε*) ≤ *m*) is the binomial distribution function at the limit *ε*.", { noIndent: true }));
C.push(P("**Answer certificates and recall.** Each delivered answer carries an Ed25519-signed record of the hashes of question and answer, its cell and epoch, the limit, the component fingerprints and any earlier answers it was built on. When a cell is revoked, every answer it issued after the last check that still saw the old component is withdrawn and re-answered by the strongest executor, and withdrawal follows the agent's answer dependency graph so that unrelated branches stay valid. Fig. 3 shows the three directions of repair, and Algorithm 2 the serving loop."));
C.push(...figure("fig3_selfheal.png", "Life of one cell. A silent change is detected after a delay; new traffic is protected from detection onwards, answers from the uncertified window are recalled, and recall follows agent dependencies."));
C.push(...algorithm("SERVE-AND-HEAL (one query *x*)", [
  "pre-filter *x*; if severe, injected or open-ended: answer with T3 (fallback)",
  "*s* ← difficulty(*x*); *c* ← cheapest certified cell for (*f*, *s*)",
  "if *c* is revoked: answer with the reference executor, *F*(*c*) by (8)",
  "*a* ← executor(*c*)(*x*); if verifier(*c*) rejects *a*: escalate one tier",
  "issue signed answer certificate for *a*; log every cost to the ledger",
  "after the call: compare served identity with label provenance",
  "every *N* queries: probes, e-process update, traffic-mix test",
  "on change set *Δ*: revoke Rev(*Δ*) by (6); recall answers of the window",
  "  replay calibration items; label only *Φ*; re-test by (3) or (10)",
  "  certified again: new epoch; otherwise keep the fail-safe route",
]));

C.push(H2("Data Collection"));
C.push(P("We used five public benchmarks with automatic grading: GSM8K [@gsm8k] and MATH-500 [@math500,math] (family *math*), MMLU-Pro [@mmlupro] (*factual*, multiple choice) and HumanEval+ and MBPP+ [@humaneval,mbpp,evalplus] (*code*, graded by hidden tests in an isolated runner). Items were split into train, calibration, audit, validation and test sets, and the test split was frozen first. Each provider offered four executors (Table IV), chosen from different model families so that agreement checks are informative. Every answer was graded automatically; the 26,782 graded answers form a label matrix over items and executors from which all policies can be replayed exactly. A local 3-billion-parameter model on a 4 GB laptop GPU served as an optional tie-break voter. Every call, including verification, retries, escalations and probes, was recorded in a cost ledger at the provider's list prices."));
C.push(...table("Experimental Setup", [1300, 1720, 1730], [
  ["Item", "Provider A", "Provider B"],
  ["T1a / T1b (cheap)", "DeepSeek-V4-Flash / MiniMax-M3", "Ministral-8B / Qwen3.7-Flash"],
  ["T2a (mid)", "Grok-4.6", "Mistral-Large-4"],
  ["T3a (strong)", "GPT-6-Astra", "Qwen3.8-Max"],
  ["Graded answers", "11,750", "15,032"],
  ["Calibration / validation", "925 / 366", "941 / 373"],
  ["Frozen test (families)", "220 of 473 (code, math)", "753 (all three)"],
], { size: 14, note: "Provider A's T2a was unavailable during the test phase, so its test covers code and math; its 220 items are those labelled before the substitution of Section IV-D." }));

C.push(H2("Statistical Analysis and Justification"));
C.push(P("The loss is binary, the number of items per cell is small and nothing is known about the error distribution, so we use an exact binomial test rather than a concentration bound. At *ε* = 5%, *δ* = 10% and a true error of 2.5%, the exact test reaches 80% power with about 290 items per cell, whereas Hoeffding's inequality needs about 2,320. Fixed-sequence testing controls the family-wise error of choosing among many candidate policies without splitting *δ* among them [@ltt], and the Bonferroni split across families makes the guarantee joint. Blind spots are reported with Clopper–Pearson intervals [@cp]. Validity is checked empirically by re-drawing the calibration/validation split 20 times: with *δ* = 10% about two exceedances of *ε* are expected by chance, and an exceedance is called significant only if the 95% lower confidence bound of the realised excess also lies above *ε*. Change detection uses one-sided binomial tests on probe flips and the e-process (7), which remains valid under continuous monitoring. All guarantees assume exchangeability within an epoch, which is exactly the assumption the watchers protect."));

// ---------------- IV. Results and discussions
C.push(H1("Results and Discussions"));
C.push(H2("Cost and Accuracy against Existing Methods"));
C.push(P("Table V compares CASCADE with the strongest model alone, a learned router (RouteLLM [@routellm], best point at matched cost), certified routing without verification (D-lite), and a prior-style certified cascade that uses one pooled blind-spot rate for all tiers, and two baselines we re-implemented on the same label matrix: a *RACER-style* router, in which the RouteLLM score decides between the cheapest and the strongest model and its threshold is certified with the same exact test as CASCADE [@racer], and *CRC*, which selects the cheapest cut points whose conformal risk bound (*k*+1)/(*n*+1) is at most *ε*, the expectation guarantee used by RouteNLP and Conformal Cascade [@routenlp,ccascade]. CASCADE matched the strongest model's accuracy at 26% of its cost. The RACER-style router was 17% cheaper still, at 0.3 points lower accuracy, and is a strong competitor. The pooled and CRC variants were cheaper only because their guarantees do not hold, as Section IV-C shows. Fig. 4 places CASCADE on the cost–accuracy plane: at limits of 1–5% it was 1.4 to 1.6 points more accurate than RouteLLM at equal or lower cost, and at a 10% limit it was 0.8 points worse, a negative result we report."));
C.push(...table("Validation Results, Provider A (n = 366, ε = 5%)", [1750, 900, 1000, 1100], [
  ["Method", "Accuracy", "Excess error", "US$ / 1k q."],
  ["Strongest only (T3a)", "91.0%", "0.0%", "3.77"],
  ["RouteLLM [@routellm] (matched cost)", "89.3%", "3.6%", "0.68"],
  ["D-lite (certified routing only)", "89.9%", "2.5%", "2.26"],
  ["Pooled blind spot (prior style)", "88.5%", "4.9%", "0.18"],
  ["CRC [@routenlp,ccascade] (re-impl.)", "88.5%", "4.9%", "0.17"],
  ["RACER-style [@racer] (re-impl.)", "90.7%", "2.5%", "0.81"],
  ["**CASCADE**", "**91.0%**", "**2.5%**", "**0.98**"],
], { size: 14, highlightRow: (i) => i === 7 }));
C.push(...figure("fig5_frontier.png", "Cost–accuracy frontier on provider A's validation split. Grey: RouteLLM at 0–100% of traffic sent to the cheapest model; blue: CASCADE at five limits ε."));

C.push(H2("Frozen Test on Two Providers"));
C.push(P("Table VI and Fig. 5 report the frozen test, opened once after the policy had been fixed. On provider A, CASCADE delivered 94.1% accuracy against 94.5% for the strongest model, with an excess error of 1.4%, inside the 5% limit, at 25% of the cost. On provider B, with different models from different families, it was slightly *more* accurate than the strongest model (90.6% against 90.4%) at 39% of the cost, with an excess of 1.5%. All three families were certified on both providers. These results answer RQ1: the bound held on unseen data, and the savings were 75% and 61%. Among the baselines, the RACER-style router was cheaper than CASCADE on provider B (US$0.33 against 0.56 per 1,000 queries, at 0.4 points lower accuracy and 2.8% excess) but 22% more expensive on provider A. We read this as a useful negative result: when a learned router separates easy from hard questions well, certifying its threshold can beat verification on cost. The self-healing layer of Section III-D does not depend on how the policy routes, so it applies unchanged to a certified RACER-style router."));
C.push(...table("Frozen Test Results (ε = 5%, δ = 10%)", [1600, 650, 820, 820, 860], [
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
  note: "Provider A's pooled-blind-spot baseline is not applicable on the test split: its ladder uses T2a, which has no test labels." }));
C.push(...figure("fig6_frozen_test.png", "Frozen test: accuracy (left) and cost (right) of the strongest model, certified routing without verification (D-lite) and CASCADE. Each panel has its own scale."));

C.push(H2("Validity of the Guarantee and the Role of the Verifier"));
C.push(P("Fig. 6 counts, over 20 random re-splits, how often each method's realised excess error exceeded *ε*. CASCADE exceeded it 0 times on provider A and once on provider B, never significantly, which is within the two exceedances expected at *δ* = 10%. The pooled-blind-spot cascade exceeded it 15 times on both providers, once significantly. CRC exceeded it 12 and 16 times, with three significant violations in total, as expected for a guarantee that holds only in expectation over calibration sets. The RACER-style router, which uses the same exact test as CASCADE, exceeded it 5 and 6 times, never significantly; its excess on held-out data was larger because a two-model router has no verifier to catch the cheap model's errors. Fig. 7 explains why: the same check accepts wrong answers at very different rates depending on which tier produced them. Visible unit tests accepted 82% of T1b's wrong programs but only 5% of T2a's, and agreement with another model let through between 33% and 43% of wrong factual answers depending on the generator. A single pooled rate understates the blind spot for some tiers and overstates it for others, which answers RQ2: estimating the blind spot per tier, and certifying the whole pipeline end to end, is what keeps the bound valid. This confirms, on a routing system, the concern raised by measurement studies [@blind,pcvc]."));
C.push(...figure("fig7_validity.png", "Re-splits (of 20) in which the realised excess error exceeded ε, for every method. Asterisks mark significant violations (95% lower bound above ε). The dashed line marks the count expected by chance at δ = 10%."));
C.push(...figure("fig4_blindspot.png", "Blind spot β of the same verifier on answers from different generator tiers (provider A audit split)."));

C.push(H2("Handling Model Changes"));
C.push(P("**Replayed swaps.** We first replaced each cheap or mid executor with the recorded answers of another one. A fixed set of 16 generic probe questions detected none of the four swaps on provider A (p = 0.053 to 1), because competent models answer easy probes alike. Probes drawn from disagreement items detected all four (p ≤ 0.0014) and every swap on provider B (p ≤ 10^−19^). Carry-over recertification needed 208 to 245 new labels instead of 924, that is 73–77% fewer (Fig. 9)."));
C.push(P("**A real substitution.** On 20 October 2026 provider A began returning a newer version identifier for requests addressed to T1a. The served-identity watcher flagged it on its first live check. As Fig. 8(a) shows, seven of ten cells were revoked: the three T1a cells, the three T1b cells and one T2a cell whose verifiers consult T1a. Before the verifier-call dependency was added, the T1b cells survived this swap, an unsafe under-revocation that the real event exposed. The new version was a mild upgrade (89.8% to 91.6% on 924 calibration items; 16 answers turned wrong and 32 turned right), and recertification needed labels for only the 157 changed answers, 83% fewer than a full recalibration. Table VII and Fig. 8(b) give the serving results. These results answer RQ3: the change was found without labels, the repair was local, and its cost was proportional to the number of changed answers."));
C.push(...table("Serving after the Real Substitution (Provider A)", [1700, 900, 900, 1250], [
  ["Serving mode", "Excess (val.)", "Excess (test)", "US$ / 1k (test)"],
  ["Before the swap", "2.46%", "1.36%", "2.16"],
  ["Static certificate (unaware)", "0.55%", "1.06%", "2.57"],
  ["N5 fail-safe while revoked", "0.00%", "0.00%", "12.16"],
  ["**N5 after carry-over recert.**", "**0.82%**", "**1.06%**", "**2.39**"],
], { size: 14, highlightRow: (i) => i === 4, note: "Validation n = 366; test n = 473 after the swap and 220 before it." }));
C.push(...figure("fig8_real_swap.png", "Real substitution. (a) Cells revoked directly and through verifier dependencies. (b) Excess error and cost on the frozen test for four serving modes."));
C.push(...figure("fig9_recert.png", "New labels needed to recertify after four replayed swaps and the real substitution: carry-over versus full recalibration of 924 items."));
C.push(P("**Recall.** In a 3,000-query stream with a swap at query 1,000, probes every 200 queries and 30% of queries built on earlier answers, every wrong answer caused by the T1a and T1b swaps was recalled and corrected (3 of 3). For the T2a swaps, following cells and the dependency graph recalled 79 answers instead of the 200 recalled by withdrawing everything in the window, 60% fewer, at US$0.35–0.75 per event. Probing every 50 queries let at most one wrong answer escape per event; probing every 800 let 14 to 21 escape."));

C.push(H2("Ablation Study"));
C.push(P("Each component sits behind a switch and is kept only if it shows a measured gain (Table VIII). Two proposed components were cut because they did not help: a value-weighted split of *δ* and a priority scheduler for recertification."));
C.push(...table("Ablation: Each Component Switched Off and On", [1500, 1650, 1600], [
  ["Component", "Off → on", "Measured effect"],
  ["Verify-and-escalate (per-tier pairing)", "D-lite → CASCADE", "US$2.26 → 0.98 per 1k; 89.9% → 91.0%"],
  ["Per-tier vs pooled blind spot", "pooled → per tier", "15 → 0 of 20 re-splits over ε"],
  ["Local tie-break voter", "off → on", "US$1.30 → 0.99 per 1k"],
  ["Disagreement probes", "generic → disagreement", "swaps detected 0/4 → 4/4"],
  ["Carry-over recertification", "full → changed only", "73–83% fewer labels"],
  ["Answer recall + dependency graph", "window → cell + graph", "200 → 79 recalls"],
  ["Traffic-mix watcher (simulated)", "off → on", "6.8 → 0.2 windows over ε, 0 labels"],
  ["Value-weighted δ (cut)", "equal → weighted", "US$0.975 → 0.993; no gain"],
], { size: 13 }));

C.push(H2("Discussion and Negative Results"));
C.push(P("The protection has a price. Because the real substitution happened to be an improvement, the unaware static certificate stayed within its limit, while CASCADE's fail-safe routing cost 4.7 times more on validation until recertification finished. This is the intended trade: CASCADE cannot know the direction of a change before measuring it, and it pays for that uncertainty with cost instead of with errors. The opposite case also occurred: on provider B, replacing T1b with T1a pushed the static certificate to 6.4% excess, above the limit; moving one tier up did not help (6.4%), and only recertification restored it (1.1%). In one replayed swap on provider A, the fail-safe map gave 4.1% excess against 3.3% for the static policy, both within the limit. Zero-label transfer with reserved slack kept no family after the real swap, because the new version rewrote most code answers in forms that are not provably equivalent. Generic probe sets failed to detect any swap, so detection rests on served identity, disagreement probes and audits."));
C.push(P("Several threats to validity remain. The benchmarks are public and of moderate difficulty: the cheapest model is within about two points of the strongest. With 366 to 753 evaluation items, accuracy differences of one to two points are within noise. Provider A's test covers two families, and its 220 items are those labelled before the swap rather than a random subset. The real swap is a single event. Latency was not measured cleanly because every run shared rate-limited keys. Finally, an adversarial provider that disguises a weaker model against every detector can only be caught by the labelled audit, after a detection delay that the guarantee must account for."));

// ---------------- V. Conclusion
C.push(H1("Conclusion"));
C.push(P("This paper introduced CASCADE, a router for pools of language models whose error bound repairs itself when the system around it changes. **Key findings.** On two independent providers and frozen test sets, the bound held (excess error 1.4% and 1.5% against a 5% limit) while cost fell by 75% and 61% compared with always using the strongest model. Estimating the verifier's blind spot per generator tier was necessary for validity: a pooled estimate exceeded the limit in 15 of 20 re-splits, CASCADE in at most one. When a provider silently substituted a model, CASCADE detected it from the served identity, revoked exactly the seven dependent cells, including four reached only through their verifiers, and recertified them with 83% fewer labels. A re-implemented RACER-style router with the same certificate was cheaper on one provider and more expensive on the other, and the Appendix proves that the certificate needs no independence assumption and that revocation with the reference fail-safe cannot raise risk."));
C.push(P("**Significance and comparison with the literature.** Learned routers [@routellm,frugal] save money without a bound; certified cascades [@racer,ccascade,pricecheck] give a bound only for the moment of calibration; substitution detectors [@iris,agentprov] find changes without consequence; and update testing [@discern] treats one model pair without routing or recall. CASCADE combines these lines into one guarantee that is tier-aware, watched, locally revocable, cheaply renewable and connected to the answers already delivered."));
C.push(P("**Limitations and future work.** The evaluation uses public benchmarks with automatic grading and one real substitution; open-ended tasks need a sound answer-equality test before carry-over can be exact. Session-level switching and certified answer brevity are implemented but not yet measured on real models, and zero-label transfer checks only the selected policy rather than the whole prefix that Proposition 5 requires. Future work will measure the false-alarm rate of disagreement probes over long deployments, evaluate harder and open-ended tasks with human-graded audits, add first-party providers, share revocation signals between deployments, and adapt the reserved slack of each cell to how often its provider changes models."));

// ---------------- Back matter
C.push(...require("./appendix.js").appendix(L.H2));
C.push(H1("Acknowledgment", false));
C.push(P("The authors thank {{[faculty guide / HoD / HoS names]}} of the School of Computer Science and Engineering, Lovely Professional University, for guidance, and the teammates who contributed API credits for the second provider."));
C.push(H1("Declaration on the Use of AI Tools", false));
C.push(P("{{[Complete truthfully before submission, following the venue's policy. Draft: The authors used an AI assistant (Claude, Anthropic) for software development and for drafting and editing parts of this manuscript. The authors reviewed, verified and revised all content, and take full responsibility for it.]}}"));
C.push(H1("Data and Code Availability", false));
C.push(P("The label matrices, run reports and source code will be released after the associated patent application has been filed."));
C.push(H1("References", false));
const REFBLOCK = () => referenceList();

// =====================================================================================
// Assemble sections: front (1 col) -> A (2 col) -> Fig.1 (1 col) -> B (2 col) -> Table I (1 col) -> C (2 col)
// =====================================================================================
const margins = { top: PAGE.top, bottom: PAGE.bottom, left: PAGE.side, right: PAGE.side, header: 500, footer: 600 };
const pageProps = (cols, type) => ({ page: { size: { width: PAGE.w, height: PAGE.h }, margin: margins },
  column: cols === 2 ? { count: 2, space: GAP, equalWidth: true } : { count: 1 }, ...(type ? { type } : {}) });
const header = new Header({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({
  text: "CONFIDENTIAL DRAFT v2 — do not submit, post or present publicly before the provisional patent application is filed",
  font: FONT, size: 14, italics: true, color: "8a8986" })] })] });
const footer = new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [
  new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16 })] })] });

const refs = REFBLOCK();
const doc = new Document({
  creator: "Polasani Varshith Rao", title: "Self-Healing Risk Certificates for Cost-Efficient LLM Routing",
  styles: { default: { document: { run: { font: FONT, size: 20 } } } },
  sections: [
    { properties: pageProps(1), headers: { default: header }, footers: { default: footer }, children: front },
    { properties: pageProps(2, SectionType.CONTINUOUS), children: A },
    { properties: pageProps(1, SectionType.CONTINUOUS), children: W1 },
    { properties: pageProps(2, SectionType.CONTINUOUS), children: B },
    { properties: pageProps(1, SectionType.CONTINUOUS), children: W2 },
    { properties: pageProps(2, SectionType.CONTINUOUS), children: [...C, ...refs] },
    { properties: pageProps(1, SectionType.CONTINUOUS), children: [new Paragraph({ children: [] })] },
  ],
});
Packer.toBuffer(doc).then(buf => {
  fs.writeFileSync(OUT, buf);
  const words = ABS.split(/\s+/).length;
  console.log("wrote", OUT, "| abstract words:", words, "| references:", L.order.length);
});
