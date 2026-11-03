// Hard (olympiad-level) suite, provider B, ladder T1 -> T3 (D-131, 2026-11-04). MEASURED on the
// validation split (n = 327) of world hard_B with the free verifiers only (the LLM judge was
// 28% complete and is left out) and without the laptop tie-break voter. Sources: the scratch
// world reports n1_report.md (20 re-splits) and baselines.md, plus per-tier label counts.
// The test split of the hard suite is frozen and was not opened.
const ABL = require("./hard_ablation.js");

module.exports = {
  calN: "807", valN: "327",
  abstractClause: "On hard benchmarks, where a cheaper model that is more accurate on average would still add 6.1% excess error, it kept the bound while pooled and conformal baselines broke theirs.",
  conclusionClause: "On hard olympiad- and graduate-level benchmarks, where a cheaper model that was more accurate on average still failed on different questions and would have added 6.1% excess error, CASCADE kept its bound, while pooled-verifier and conformal baselines broke theirs with 4 and 5 significant violations.",
  negative: ABL.negative,
  section: [
    "The hard suite separates the tiers sharply (Table V). On the validation split, T1a (Ministral-8B) solved 14% to 45% of the items of each benchmark, 28 to 45 points fewer than T3a, while T1b (Qwen3.7-Flash) matched or beat T3a on every benchmark (43% against 42% on Omni-MATH, 93% against 86% on OlympiadBench, 50% against 50% on SuperGPQA and 76% against 63% on CodeContests) at 4% of its cost. Average accuracy hides what a guarantee needs, however. The two models fail on different questions, so answering every query with T1b would add 6.1% excess error over T3a on validation and 7.4% on calibration, above the 5% limit in every family on the calibration split. A RouteLLM router tuned to stay within one point of T3a's accuracy collapsed to exactly this policy.",
    "CASCADE certified all three families on 807 calibration items: code by routing alone (n = 113, p = 0.003), factual items by routing alone (n = 330, p = 0.031) and mathematics with verify-and-escalate (n = 364, p < 10^−4^). Over 20 re-splits its realised excess exceeded 5% twice, never significantly, whereas the pooled-blind-spot cascade did so 16 times with 4 significant violations and CRC 17 times with 5. The verifier's dependence on the generator showed again: on factual items, agreement with T1b accepted 39% of T3a's wrong answers but only 15% of T1a's. A free LLM judge (Command-A) was too weak to help on these items, accepting 78% of the wrong answers among the 2,190 it graded, and was left out. " + ABL.sentence,
  ],
  tableCaption: "Hard Suite, Provider B (Validation, n = 327)",
  tableWidths: [1640, 760, 700, 760, 890],
  tableRows: [
    ["Method", "Accuracy", "Excess", "US$ / 1k q.", "Re-splits over ε (sig.)"],
    ["Strongest only (T3a)", "56.3%", "0.0%", "8.81", "0 (0)"],
    ["Cheaper T1b only / RouteLLM", "59.6%", "6.1%", "0.37", "no bound"],
    ["D-lite (certified routing only)", "53.2%", "3.1%", "8.69", "4 (0)"],
    ["Pooled blind spot (prior style)", "54.7%", "4.6%", "8.06", "16 (4)"],
    ["CRC (re-impl.)", "52.0%", "4.3%", "8.56", "17 (5)"],
    ["RACER-style (re-impl.)", "57.5%", "1.8%", "5.51", "7 (0)"],
    ["**CASCADE**", "**54.1%**", "**2.1%**", "**8.54**", "**2 (0)**"],
    ...ABL.rows,
  ],
  highlightRow: (i) => i === 7,
  tableNote: "Per-benchmark accuracy of T1a / T1b / T3a: Omni-MATH 14% / 43% / 42%, OlympiadBench 45% / 93% / 86%, SuperGPQA 19% / 50% / 50%, CodeContests 18% / 76% / 63%. T1b-only and RouteLLM carry no certificate; their excess over T3a is 6.1% on validation and 7.4% on calibration." + ABL.note,
};
