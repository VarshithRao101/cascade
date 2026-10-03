"""N4 evaluation (P3): output tokens and accuracy per length class + validity re-splits.

Replays the validation split from length labels: each item is routed by the calibrated
routing policy, then delivered at shift(L̂, offset_family). Compared against:
  always-L3 (detailed) and the default prompt without a length class (the plain label
  matrix, i.e. the shared pre-prompt only).
Reports accuracy per DELIVERED length class (spec: brevity must not hide omissions).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from certcascade.calibration.bounds import clopper_pearson_lcb
from certcascade.calibration.length_fit import LengthPoint, _k, fit_length, length_loss
from certcascade.calibration.n1 import delivered_executor
from certcascade.concise.length_policy import CLASSES
from certcascade.estimator import DifficultyEstimator
from certcascade.evalkit.matrix import (
    executor_order,
    load_length_matrix,
    load_matrix,
    load_verifier_matrix,
)
from certcascade.router.policy import CalibratedPolicy
from certcascade.runtime import Runtime


@dataclass
class LengthReport:
    n: int
    tokens_n4: float
    tokens_l3: float
    tokens_default: float
    acc_n4: float
    acc_l3: float
    excess_vs_l3: float
    per_class: dict[str, tuple[int, float]] = field(default_factory=dict)  # n, accuracy
    resplits: int = 0
    raw_exceed: int = 0
    significant: int = 0


def _points(rt: Runtime, est: DifficultyEstimator, pol: CalibratedPolicy,
            splits: list[str]) -> tuple[list[LengthPoint], dict[str, int]]:
    ex = executor_order(rt.cfg)
    items = load_matrix(rt.db, splits, ex)
    lm = load_length_matrix(rt.db)
    default_tokens = {r[0] + "|" + r[1]: int(r[2]) for r in rt.db.query(
        "SELECT item_id, executor_id, tokens_out FROM labels WHERE sample=0")}
    preds = est.predict_many([x.item.question for x in items])
    vm = load_verifier_matrix(rt.db)
    pts, dtok = [], {}
    for x, p in zip(items, preds, strict=True):
        tp = pol.for_task(x.task_type)
        e = ex[-1] if tp is None else delivered_executor(
            tp, x.item.id, x.task_type, p.score, p.uncertainty, x.correct, x.cost, vm)
        row = lm.get(x.item.id, {}).get(e)
        if row and len(row) == len(CLASSES):
            pts.append(LengthPoint(x.item.id, x.task_type, p.length_class,
                                   {c: row[c][0] for c in CLASSES},
                                   {c: row[c][1] for c in CLASSES}))
            dtok[x.item.id] = default_tokens.get(f"{x.item.id}|{e}", 0)
    return pts, dtok


def evaluate_length(rt: Runtime, est: DifficultyEstimator, pol: CalibratedPolicy,
                    resplits: int = 20, seed: int = 20261002) -> LengthReport:
    pts, dtok = _points(rt, est, pol, ["validation"])
    n = len(pts)
    if n == 0:
        raise RuntimeError("no length labels on the validation split: run "
                           "`cascade labels-length` (paid; dry-run first)")
    delivered = []
    for p in pts:
        lp = pol.length_policy(p.family)
        delivered.append(lp.deliver(p.predicted) if lp else "L3")
    rep = LengthReport(
        n=n,
        tokens_n4=sum(p.tokens[d] for p, d in zip(pts, delivered, strict=True)) / n,
        tokens_l3=sum(p.tokens["L3"] for p in pts) / n,
        tokens_default=sum(dtok[p.item_id] for p in pts) / n,
        acc_n4=sum(p.correct[d] for p, d in zip(pts, delivered, strict=True)) / n,
        acc_l3=sum(p.correct["L3"] for p in pts) / n,
        excess_vs_l3=sum(length_loss(p, d) for p, d in zip(pts, delivered, strict=True)) / n,
    )
    for c in CLASSES:
        sel = [p.correct[c] for p, d in zip(pts, delivered, strict=True) if d == c]
        rep.per_class[c] = (len(sel), sum(sel) / len(sel) if sel else 0.0)

    # Validity: re-split calibration ∪ validation, refit offsets, test on the other half.
    pool, _ = _points(rt, est, pol, ["calibration", "validation"])
    n_cal = len(_points(rt, est, pol, ["calibration"])[0])
    fams = pol.meta.get("families") or {f: [f] for f in {p.family for p in pool}}
    rng = random.Random(seed)
    eps = rt.cfg.policy.length_epsilon
    for _ in range(resplits):
        sh = pool[:]
        rng.shuffle(sh)
        cal, test = sh[:n_cal], sh[n_cal:]
        lps = fit_length(cal, eps, rt.cfg.policy.length_delta, fams)
        raw = sig = False
        for fam, members in fams.items():
            lp = lps[fam]
            tp = [p for p in test if p.family in members]
            if not tp or not lp.certified:
                continue
            k = _k(tp, lp.offset)
            raw |= k / len(tp) > eps
            sig |= clopper_pearson_lcb(k, len(tp), 0.05) > eps
        rep.raw_exceed += raw
        rep.significant += sig
    rep.resplits = resplits
    return rep


def format_length_report(r: LengthReport, eps: float) -> str:
    save_l3 = 1 - r.tokens_n4 / r.tokens_l3 if r.tokens_l3 else 0.0
    save_def = 1 - r.tokens_n4 / r.tokens_default if r.tokens_default else 0.0
    lines = [
        f"N4 on 'validation' (n={r.n}; routed executor; class = shift(predicted, offset))",
        "| Policy | mean output tokens | accuracy |",
        "|---|---|---|",
        f"| always L3 (detailed) | {r.tokens_l3:.1f} | {r.acc_l3:.1%} |",
        f"| default prompt (no length class) | {r.tokens_default:.1f} | n/a |",
        f"| N4 certified length | {r.tokens_n4:.1f} | {r.acc_n4:.1%} |",
        "",
        f"Output tokens saved: {save_l3:.0%} vs always-L3, {save_def:.0%} vs default prompt. "
        f"Excess omission vs L3: {r.excess_vs_l3:.1%} (eps_len {eps:.0%}).",
        "Accuracy per delivered class: " + ", ".join(
            f"{c} n={n} acc={a:.1%}" for c, (n, a) in r.per_class.items()),
        f"Validity over {r.resplits} re-splits: raw exceedances {r.raw_exceed}, "
        f"significant violations {r.significant} (delta {0.10:.0%}).",
    ]
    return "\n".join(lines)
