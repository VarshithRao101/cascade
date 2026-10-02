"""`cascade calibrate`: train estimator (train split) -> score items -> certify policy
(calibration split, order from train) -> save artifacts -> write cells to the registry."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from certcascade.calibration.cells import build_cells
from certcascade.calibration.fit import CalPoint, calibrate
from certcascade.estimator import DifficultyEstimator, ordinal_target
from certcascade.estimator.features import Featurizer
from certcascade.evalkit.matrix import LabeledItem, executor_order, load_matrix
from certcascade.router.policy import CalibratedPolicy
from certcascade.runtime import Runtime


@dataclass
class CalibrationRun:
    policy: CalibratedPolicy
    estimator: DifficultyEstimator
    n_train: int
    n_cal: int
    cells_written: int
    seconds: float


def to_points(est: DifficultyEstimator, items: list[LabeledItem]) -> list[CalPoint]:
    preds = est.predict_many([x.item.question for x in items])
    # Task type for calibration comes from the dataset (ground truth), not the classifier,
    # so families are well defined; the classifier is used at serving time.
    return [CalPoint(x.item.id, x.task_type, p.score, p.uncertainty, x.correct, x.cost)
            for x, p in zip(items, preds, strict=True)]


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
    feat.save()
    policy = calibrate(tr_pts, cal_pts, executors, eps, dlt,
                       guarantee or cfg.policy.guarantee, margin, min_family_n, est.version)
    est.save(art / "estimator.joblib")
    policy.save(art / "policy.json")
    fps = {eid: ex.fingerprint() for eid, ex in rt.pipeline.executors.items()}
    cells = build_cells(policy, cal_pts, fps)
    for c in cells:
        rt.pipeline.registry.upsert(c)
    return CalibrationRun(policy, est, len(train), len(cal), len(cells), time.time() - t0)
