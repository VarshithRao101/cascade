"""`cascade calibrate`: train estimator (train split) -> score items -> certify policy
(calibration split, order from train) -> save artifacts -> write cells to the registry."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from certcascade.calibration.cells import build_cells
from certcascade.calibration.fit import CalPoint, calibrate, families_for
from certcascade.calibration.length_fit import LengthPoint, fit_length
from certcascade.calibration.length_fit import to_dict as length_to_dict
from certcascade.calibration.n1 import (
    attach_verdicts,
    delivered_executor,
    pairings_for,
    save_audits,
)
from certcascade.concise.length_policy import CLASSES
from certcascade.core.ids import sha
from certcascade.estimator import DifficultyEstimator, ordinal_target
from certcascade.estimator.features import Featurizer
from certcascade.evalkit.matrix import (
    LabeledItem,
    executor_order,
    load_length_matrix,
    load_matrix,
    load_verifier_matrix,
)
from certcascade.router.policy import CalibratedPolicy
from certcascade.runtime import Runtime
from certcascade.verifiers import verifier_family


@dataclass
class CalibrationRun:
    policy: CalibratedPolicy
    estimator: DifficultyEstimator
    n_train: int
    n_cal: int
    cells_written: int
    seconds: float
    n_audit: int = 0
    audit_cells: int = 0


def to_points(est: DifficultyEstimator, items: list[LabeledItem]) -> list[CalPoint]:
    preds = est.predict_many([x.item.question for x in items])
    # Task type for calibration comes from the dataset (ground truth), not the classifier,
    # so families are well defined; the classifier is used at serving time.
    return [CalPoint(x.item.id, x.task_type, p.score, p.uncertainty, x.correct, x.cost)
            for x, p in zip(items, preds, strict=True)]


def fit_length_policy(rt: Runtime, est: DifficultyEstimator, policy: CalibratedPolicy,
                      train: list[LabeledItem], cal: list[LabeledItem],
                      executors: list[str]) -> str:
    """N4 (P3): train the length head and certify per-family length offsets, if length
    labels exist. Needed class = shortest class at which the STRONGEST executor was correct
    (L3 if never). Calibration points use the executor the routing policy actually picks."""
    lm = load_length_matrix(rt.db)
    strongest = executors[-1]

    def needed(item_id: str) -> str | None:
        row = lm.get(item_id, {}).get(strongest)
        if not row or len(row) < len(CLASSES):
            return None
        return next((c for c in CLASSES if row[c][0]), "L3")

    tr = [(x, needed(x.item.id)) for x in train]
    tr = [(x, n) for x, n in tr if n]
    if len(tr) < 50:
        return "no length labels: length policy not fitted (heuristic classes)"
    rows = [lm[x.item.id][strongest] for x, _ in tr]
    est.fit_length_probs([x.item.question for x, _ in tr],
                         {c: [r[c][0] for r in rows] for c in CLASSES})
    preds = est.predict_many([x.item.question for x in cal])
    vm = load_verifier_matrix(rt.db)
    pts: list[LengthPoint] = []
    for x, p in zip(cal, preds, strict=True):
        tp = policy.for_task(x.task_type)
        ex = executors[-1] if tp is None else delivered_executor(
            tp, x.item.id, x.task_type, p.score, p.uncertainty, x.correct, x.cost, vm)
        row = lm.get(x.item.id, {}).get(ex)
        if row and len(row) == len(CLASSES):
            pts.append(LengthPoint(x.item.id, x.task_type, p.length_class,
                                   {c: row[c][0] for c in CLASSES},
                                   {c: row[c][1] for c in CLASSES}))
    fams = {f: m for f, m in policy.meta["families"].items()}
    pols = fit_length(pts, rt.cfg.policy.length_epsilon, rt.cfg.policy.length_delta, fams)
    policy.length = length_to_dict(pols)
    policy.estimator_version = est.version
    return f"length policy fitted on {len(pts)} calibration points, head on {len(tr)}"


def run_calibration(rt: Runtime, epsilon: float | None = None, delta: float | None = None,
                    guarantee: str | None = None, margin: bool = True,
                    min_family_n: int = 100) -> CalibrationRun:
    t0 = time.time()
    cfg = rt.cfg
    prof = cfg.policy.profiles["cascade"]
    eps = epsilon if epsilon is not None else prof.epsilon
    dlt = delta if delta is not None else prof.delta
    executors = executor_order(cfg)
    art = Path(cfg.settings.artifacts_dir)
    feat = Featurizer(art / "embeddings_cache.npz")
    est = DifficultyEstimator(feat)
    train = load_matrix(rt.db, ["train"], executors)
    cal = load_matrix(rt.db, ["calibration"], executors)
    if not train or not cal:
        raise RuntimeError("no labels for train/calibration; run `cascade labels` first")
    est.fit([x.item.question for x in train],
            [ordinal_target([x.correct[e] for e in executors]) for x in train],
            [x.task_type for x in train], k=len(executors))
    tr_pts, cal_pts = to_points(est, train), to_points(est, cal)
    # N1 (P4): verifier verdicts, blind-spot audits on the audit split, pairing.
    vm = load_verifier_matrix(rt.db)
    audit_pts = to_points(est, load_matrix(rt.db, ["audit"], executors)) if vm else []
    for pts in (tr_pts, cal_pts, audit_pts):
        attach_verdicts(pts, vm)
    feat.save()
    families = families_for(cal_pts, min_family_n)
    pairings = pairings_for(
        audit_pts, families, executors, eps, rt.pipeline.flags, cfg.verifiers.pairing,
        {sm.id: sm.family for _, sm in cfg.models.all_submodels()},
        {v.id: verifier_family(cfg, v.id) for v in cfg.verifiers.verifiers})
    n_audit_cells = save_audits(rt.db, audit_pts, families, executors) if audit_pts else 0
    policy = calibrate(tr_pts, cal_pts, executors, eps, dlt,
                       guarantee or cfg.policy.guarantee, margin, min_family_n, est.version,
                       pairings, cfg.policy.max_escalations)
    length_note = fit_length_policy(rt, est, policy, train, cal, executors)
    policy.meta["length_note"] = length_note
    # N2 (P5): certify session hysteresis parameters (needs a drift model; else skipped).
    from certcascade.evalkit.n2_eval import fit_session_policy, history_tokens

    sp = fit_session_policy(cfg, policy, rt.pipeline.flags, tr_pts, cal_pts,
                            history_tokens(train + cal), executors, eps)
    policy.meta["session"] = sp.to_meta() if sp else None
    # Break-even gates (P5): S3a regression on train, S3b path-cost stats on calibration.
    from certcascade.calibration.n1 import family_of
    from certcascade.evalkit.n2_eval import task_policies
    from certcascade.router.breakeven import fit_breakeven

    texts = {x.item.id: x.item.question for x in train + cal}
    overhead = cfg.prices.cpu_per_second * 0.02 + cfg.policy.latency_value_per_s * 0.02
    policy.meta["breakeven"] = fit_breakeven(
        tr_pts, cal_pts, texts, task_policies(policy, tr_pts + cal_pts),
        family_of(policy.meta["families"]), overhead).to_meta()
    est.save(art / "estimator.joblib")
    policy.save(art / "policy.json")
    # N5 deps: identity + metadata, plus the current behavioral baseline if one exists.
    from certcascade.certificate.fingerprint import FingerprintStore, metadata_fp
    from certcascade.evalkit.prompts import TEMPLATE_HASH

    store = FingerprintStore(rt.db)
    fps = {eid: metadata_fp(ex) for eid, ex in rt.pipeline.executors.items()}
    fps.update({f"{eid}@meta": metadata_fp(ex) for eid, ex in rt.pipeline.executors.items()})
    for eid in rt.pipeline.executors:
        if store.current_baseline(eid):
            fps[f"{eid}@probe"] = store.current_baseline(eid)
    fps.update({f"verifier:{v.id}": sha(v.model_dump_json(), 16)
                for v in cfg.verifiers.verifiers})
    fps["template"] = TEMPLATE_HASH
    cells = build_cells(policy, cal_pts, fps)
    for c in cells:
        rt.pipeline.registry.upsert(c)
    rt.pipeline.registry.retire_except({c.key.cell_id for c in cells},
                                       f"superseded by policy {policy.version}")
    return CalibrationRun(policy, est, len(train), len(cal), len(cells), time.time() - t0,
                          len(audit_pts), n_audit_cells)
