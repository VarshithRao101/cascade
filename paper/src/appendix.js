// Appendix: formal statements and proofs (paper v2, 2026-10-25).
// Every statement matches the implementation it describes; where the implementation is
// narrower than the statement, the text says so.
const { D, P, BUL, H1, eq, M } = require("./lib.js");
const { MathSubScript, MathSuperScript, MathRoundBrackets, MathFraction } = D;
const sub = (b, s) => new MathSubScript({ children: [M(b)], subScript: [M(s)] });
const br = (c) => new MathRoundBrackets({ children: c });
const frac = (n, d) => new MathFraction({ numerator: n, denominator: d });

function appendix(H2) {
  const A = [];
  A.push(H1("Appendix: Proofs of the Guarantees", false));
  A.push(P("This appendix states the assumptions under which the certificate holds and proves the claims used in Section III. Notation follows Table III. For a family *f* and policy *λ*, *ℓ*~λ~ is the excess loss (1) of the delivered answer of the *whole* pipeline (route, generate, verify, escalate, vote), and *R*~f~(*λ*) its expectation.", { noIndent: true }));
  A.push(H2("Assumptions"));
  [
    "**A1 (exchangeability within an epoch).** The calibration items of family *f* and the queries served in the same epoch are independent draws from one distribution, including the randomness of generation and verification.",
    "**A2 (independent selection data).** The order *λ*~1~ ≺ … ≺ *λ*~m~ is fixed from the training split and the verifier pairing from the audit split; neither uses the calibration split.",
    "**A3 (complete dependencies).** deps(*c*) contains every executor on any escalation path from *c*, every verifier on that path together with every executor the verifier calls, the local voter, the router, the policy, the prompt template and the reference (strongest) executor.",
    "**A4 (sound equality).** If two answers are judged equal, their correctness is equal.",
  ].forEach(t => A.push(BUL(t)));

  A.push(H2("Validity of the Family Certificate"));
  A.push(P("**Theorem 1.** Under A1 and A2, the policy *λ̂*~f~ returned by Algorithm 1 satisfies *P*(*R*~f~(*λ̂*~f~) > *ε*) ≤ *δ*~f~, and the certificates of all *F* families hold jointly with probability at least 1−*δ*.", { noIndent: true }));
  A.push(P("*Proof.* Fix *j*. By A1, the losses of *λ*~j~ on the *n* calibration items are independent Bernoulli variables with mean *R*~f~(*λ*~j~), so *k*~j~ ∼ Bin(*n*, *R*~f~(*λ*~j~)). Under the null *H*~j~: *R*~f~(*λ*~j~) > *ε*, *k*~j~ is stochastically larger than Bin(*n*, *ε*), hence the p-value (3) satisfies *P*(*p*~j~ ≤ *t*) ≤ *t* for every *t*. Let *j*~0~ be the first index whose null is true; by A2 it is fixed before the calibration data are seen. The procedure certifies a prefix of the sequence, so any certified candidate with *R*~f~ > *ε* implies that index *j*~0~ was certified, i.e. that its p-value was at most *δ*~f~, an event of probability at most *δ*~f~. The selected policy is a certified candidate, which proves the first claim. The joint claim follows from the union bound, Σ~f~ *δ*~f~ = *δ*. ∎"));
  A.push(P("Three remarks follow. (i) Nothing in the proof refers to how the verifier's errors relate to the generator's: *k*~j~ counts delivered errors of the whole pipeline, so no independence assumption is needed. (ii) Testing with *k*~j~ + *r* in place of *k*~j~ (reserved slack) only increases the p-value and therefore keeps the guarantee. (iii) A pooled family certifies the risk of the pooled mixture, not of each member task."));

  A.push(H2("Why Composed Bounds Can Fail"));
  A.push(P("**Proposition 2.** A bound obtained by inserting a pooled blind spot into (5) can certify a policy whose true risk exceeds *ε*.", { noIndent: true }));
  A.push(P("*Example.* Let a cheap tier err with *p* = 0.2, let its verifier never reject correct answers (*φ* = 0), and let the verifier's blind spot on this tier be *β* = 0.4, while the blind spot pooled over all tiers is 0.1. Equation (5) with the pooled value gives"));
  A.push(eq([frac([M("0.1·0.2")], [M("0.1·0.2+0.8")]), M("≈0.024≤ε=0.05,")]));
  A.push(P("whereas the true delivered error is 0.08/0.88 ≈ 0.091 > *ε*. Per-tier blind spots of 0.05 to 0.82 for one verifier were measured in Fig. 7, and the pooled baseline exceeded *ε* in 15 of 20 re-splits (Fig. 6). ∎", { noIndent: true }));

  A.push(H2("Revocation Preserves the Bound"));
  A.push(P("**Theorem 3.** Suppose that, in an epoch where the certificate of family *f* holds, the components in *Δ* change, every cell in Rev(*Δ*) is revoked and its traffic is answered by the reference executor. Under A1 and A3, the excess risk of the family after the change is at most its risk before the change, and hence at most *ε*.", { noIndent: true }));
  A.push(P("*Proof.* Take a query *x* that enters a cell *c*. If *c* is not revoked, then by A3 no component on any path of *c* changed, nor did the reference; the delivered answer and its excess loss therefore have the same distribution as before. If *c* is revoked, the reference executor answers, and the excess loss of the reference over itself is zero by definition (1). So the loss after the change equals the loss before on non-revoked traffic and is zero on revoked traffic; taking expectations gives *R*~f~^new^ ≤ *R*~f~(*λ̂*~f~) ≤ *ε*. ∎"));
  A.push(P("Two consequences shaped the implementation. A3 must include the models that a verifier calls: without them, the T1b cells of Section IV-D would have survived the T1a substitution, violating the premise of Theorem 3. A3 must also include the reference executor for every cell, because (1) is measured against it; writing this proof showed that cells which never escalate did not yet record the reference, and the cell builder was corrected (D-121). The theorem covers the reference fail-safe used by the live registry. The cheaper *one-tier-up* variant evaluated in the swap studies is a heuristic without this guarantee, and it failed once (6.4% excess on provider B)."));

  A.push(H2("Carry-Over Recertification Is Exact"));
  A.push(P("**Theorem 4.** Under A1, A2 and A4, and if the changed component was not selected using the calibration split, recertification that carries labels for items outside *Φ* and labels the items in *Φ* yields exactly the losses of a full relabelling. Rerunning Algorithm 1 on these losses therefore gives a certificate for the new epoch with the guarantee of Theorem 1, at a cost of |*Φ*| labels.", { noIndent: true }));
  A.push(P("*Proof.* For *i* ∉ *Φ* the delivered answers before and after the change are equal, so by A4 their correctness and the reference's correctness are unchanged, and the carried loss equals the loss a fresh label would give. For *i* ∈ *Φ* fresh labels are obtained. The losses, and hence every *k*~j~ and every p-value, coincide with those of a full relabelling. The calibration items are exchangeable with the new epoch's traffic (A1) and were not used to choose the new component, so Theorem 1 applies to the new epoch. ∎"));
  A.push(P("Answer equality is sound for numeric, multiple-choice and identical-program answers. Nondeterministic generation only enlarges *Φ* (more labels), and never weakens the result."));

  A.push(H2("Keeping a Certificate without Labels"));
  A.push(P("**Proposition 5.** Let *d* be the number of calibration items of family *f* whose delivered answer can change. If *G*(*k*~j~ + *d*) ≤ *δ*~f~ for every candidate *j* up to and including the selected one, then the fixed-sequence procedure run on the new (unobserved) losses would certify at least that prefix, so keeping *λ̂*~f~ is valid for the new epoch.", { noIndent: true }));
  A.push(P("*Proof.* Each changed item changes a loss by at most one, so *k*~j~′ ≤ *k*~j~ + *d* and, since *G* is increasing, *p*~j~′ = *G*(*k*~j~′) ≤ *G*(*k*~j~ + *d*) ≤ *δ*~f~ for every *j* in the prefix. The argument of Theorem 1 then applies to the new losses. ∎"));
  A.push(P("Our implementation checks this condition for the selected policy only, with *d* counting every changed item of the family. It is therefore not yet the full statement, and no result in Section IV relies on zero-label transfer (it kept no family after the real substitution)."));

  A.push(H2("Guarantee over Time"));
  A.push(P("**Theorem 6.** Under A1–A4, let a deployment go through *E* epochs, each started by a certification or recertification with failure probability *δ*. With probability at least 1−*Eδ*, at every time outside an *undetected window* (from a change until its detection), every family's excess risk is at most *ε*. In an epoch without any change, the sequential audit (7) raises a false alarm with probability at most *α*.", { noIndent: true }));
  A.push(P("*Proof.* Apply Theorem 1 to each epoch and take a union bound over the *E* epochs. Within an epoch, a time outside an undetected window either has no change since certification, so Theorem 1 applies directly, or follows a detected change, so Theorem 3 applies, or follows recertification, which starts a new epoch (Theorem 4). Under no change, (7) is a non-negative supermartingale with initial value 1 when each *ℓ*~i~ has mean at most *ε*, and Ville's inequality [@ville] bounds the probability that it ever reaches 1/*α* by *α*. ∎"));
  A.push(P("The undetected window cannot be removed without assuming that every change is detected instantly. Its length is bounded by the interval between identity and probe checks for changes that alter the served identity or behaviour, and otherwise by the detection delay of the audit. In simulation the audit needed a median of 74 labelled answers to detect a jump to 15% risk; in the recall study, probing every 50 queries let at most one wrong answer escape per event. Answer recall (Fig. 3) repairs the answers delivered inside the window."));
  return A;
}
module.exports = { appendix };
