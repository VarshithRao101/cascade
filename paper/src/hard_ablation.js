// Post hoc ablation on the hard suite (D-131): symmetric dominance pruning (CASCADE_PRUNE_SYMMETRIC=1),
// decided on the training split but introduced after the hard-suite validation results were seen.
// MEASURED, scratch world hardB_sym: validation n = 327, 20 re-splits. Not applied to the main suite.
module.exports = {
  rows: [
    ["D-lite, symmetric pruning†", "59.6%", "2.8%", "4.55", "9 (0)"],
    ["CASCADE, symmetric pruning†", "60.9%", "1.5%", "5.14", "8 (0)"],
  ],
  sentence: "The certified policy was conservative, however: it cost 97% as much as the strongest model, while the RACER-style router, certified with the same exact test, cost 63% as much at higher accuracy and stayed valid (7 raw exceedances, none significant). The reason lies in the ladder. Executors are ordered by list price, which placed T1b before T1a, and our pruning rule removes a rung only when a later, dearer rung dominates it; here the earlier T1b dominated T1a, so the band between them went to the weakest model. A symmetric rule that also lets an earlier rung dominate, decided on the training split alone, removes T1a. With it CASCADE reached 60.9% accuracy, above both the strongest model and the RACER-style router, at 1.5% excess and US$5.14 per 1,000 queries (58% of the strongest model's cost), with 8 raw and no significant exceedances in 20 re-splits; routing alone on the pruned ladder was cheaper (US$4.55) but less accurate, and CRC on it was cheaper again but broke its bound significantly twice. We report the symmetric rule as a post hoc ablation: it was introduced after these validation results were seen, it would also change the main-suite ladders, and it awaits confirmation on the frozen hard test split.",
  negative: "On the hard suite the default ladder kept a rung that a cheaper rung dominated, so the certified policy saved only 3% against the strongest model while the certified RACER-style router saved 37% (Section V-D).",
  note: " †Symmetric dominance pruning, chosen on the training split after the validation results above were seen (post hoc); not applied to the main suite.",
};
