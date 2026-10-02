"""Difficulty estimator (S2): score s in [0,10], uncertainty u, task type, verifiable flag,
length class, severity (docs/06 §3, docs/08 §1).

Training target (spec doc 1 §4): the ordinal index of the CHEAPEST executor that answered
correctly (0 = cheapest tier ... K-1 = strongest), with K meaning "none correct". The
score is that ordinal rescaled to [0,10]. A bootstrap ensemble of ridge regressors gives
the mean (score) and the spread (uncertainty). Validity of the risk guarantee does NOT
depend on how good this estimator is: certification is end-to-end on calibration data
(docs/08 §3); a better estimator only makes certified routing cheaper.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np

from certcascade.core.ids import sha
from certcascade.core.types import Estimate
from certcascade.estimator.features import EMBED_MODEL, Featurizer

N_MODELS = 5
SEED = 20261002
_SEVERE = re.compile(
    r"(?i)\b(diagnos|dosage|symptom|prescri|lawsuit|legal advice|contract|invest|stock|"
    r"tax|password|exploit|malware|vulnerab|suicid|overdose)\w*")
# Fallback length class when no length head is trained (heuristic; N4 replaces it).
LENGTH_BY_TASK = {"math": "L1", "code": "L2", "factual": "L0", "reasoning": "L1",
                  "chat": "L1", "other": "L1"}
VERIFIABLE = {"math", "code", "factual"}


def ordinal_target(correct_by_exec: list[int]) -> int:
    """Index of the cheapest correct executor (list ordered cheap -> strong); K if none."""
    for i, c in enumerate(correct_by_exec):
        if c:
            return i
    return len(correct_by_exec)


@dataclass
class TrainReport:
    n_train: int
    executors: list[str]
    task_types: list[str]
    version: str
    seconds: float
    target_hist: dict[int, int] = field(default_factory=dict)


class DifficultyEstimator:
    def __init__(self, featurizer: Featurizer | None = None) -> None:
        self.featurizer = featurizer or Featurizer()
        self.regs: list = []
        self.task_clf = None
        self.task_types: list[str] = []
        self.k: int = 3
        self.version = "untrained"
        self.resid_scale = 1.0
        self.length_clf = None  # N4: predicts the needed length class (P3)

    # ------------------------------------------------------------------ fit
    def fit(self, texts: list[str], targets: list[int], tasks: list[str], k: int) -> TrainReport:
        from sklearn.linear_model import LogisticRegression, Ridge

        t0 = time.time()
        x = self.featurizer.transform(texts)
        y = np.asarray(targets, dtype=np.float32)
        rng = np.random.default_rng(SEED)
        self.k = k
        self.regs = []
        for _ in range(N_MODELS):
            idx = rng.integers(0, len(y), len(y))
            self.regs.append(Ridge(alpha=3.0).fit(x[idx], y[idx]))
        preds = np.stack([r.predict(x) for r in self.regs])
        resid = np.abs(preds.mean(0) - y)
        spread = preds.std(0) + 1e-6
        # scale the ensemble spread so u roughly covers the median residual (heuristic)
        self.resid_scale = float(np.median(resid) / np.median(spread))
        self.task_types = sorted(set(tasks))
        if len(self.task_types) > 1:
            self.task_clf = LogisticRegression(max_iter=2000).fit(x, tasks)
        self.version = "est-" + sha(f"{EMBED_MODEL}|{len(texts)}|{sum(targets)}|{k}|"
                                    f"{','.join(self.task_types)}", 10)
        hist = {int(v): int((y == v).sum()) for v in np.unique(y)}
        return TrainReport(len(texts), [], self.task_types, self.version, time.time() - t0, hist)

    def fit_length(self, texts: list[str], needed: list[str]) -> dict[str, int]:
        """Train the length head on `needed` = shortest class whose answer was correct."""
        from sklearn.linear_model import LogisticRegression

        x = self.featurizer.transform(texts)
        if len(set(needed)) > 1:
            self.length_clf = LogisticRegression(max_iter=2000).fit(x, needed)
        self.version = self.version + "+len"
        return {c: needed.count(c) for c in sorted(set(needed))}

    # -------------------------------------------------------------- predict
    def predict_many(self, texts: list[str]) -> list[Estimate]:
        x = self.featurizer.transform(texts)
        preds = np.stack([r.predict(x) for r in self.regs])
        mean, spread = preds.mean(0), preds.std(0) * self.resid_scale
        scale = 10.0 / self.k
        tasks = (self.task_clf.predict(x) if self.task_clf is not None
                 else [self.task_types[0] if self.task_types else "other"] * len(texts))
        lengths = (list(self.length_clf.predict(x)) if self.length_clf is not None
                   else [None] * len(texts))
        out = []
        for text, m, s, task, lc in zip(texts, mean, spread, tasks, lengths, strict=True):
            task = str(task)
            out.append(Estimate(
                score=float(np.clip(m * scale, 0.0, 10.0)),
                uncertainty=float(min(10.0, max(0.0, s * scale))),
                task_type=task if task in LENGTH_BY_TASK else "other",
                verifiable=task in VERIFIABLE,
                length_class=(str(lc) if lc  # type: ignore[arg-type]
                              else LENGTH_BY_TASK.get(task, "L1")),
                severity=0.8 if _SEVERE.search(text) else 0.1,
                estimator_version=self.version,
            ))
        return out

    def predict(self, text: str) -> Estimate:
        return self.predict_many([text])[0]

    # ----------------------------------------------------------- persistence
    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({"regs": self.regs, "task_clf": self.task_clf, "task_types": self.task_types,
                     "k": self.k, "version": self.version, "resid_scale": self.resid_scale,
                     "length_clf": self.length_clf,
                     "embed_model": EMBED_MODEL}, path)

    @classmethod
    def load(cls, path: str | Path, featurizer: Featurizer | None = None) -> DifficultyEstimator:
        d = joblib.load(path)
        est = cls(featurizer)
        est.regs, est.task_clf, est.task_types = d["regs"], d["task_clf"], d["task_types"]
        est.k, est.version, est.resid_scale = d["k"], d["version"], d["resid_scale"]
        est.length_clf = d.get("length_clf")
        return est
