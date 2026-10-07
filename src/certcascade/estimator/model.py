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
# D-090: a question with >= 3 lettered options and no math markup is multiple choice
# ("factual"). The classifier only saw long benchmark MC items and called a short live
# question with inline options "math". Measured on every split: 0/1,885 math/code items
# flagged, 999/1,120 MMLU-Pro flagged (the rest keep the classifier's answer).
_MC_OPTION = re.compile(r"(?m)(^|\s)\(?[A-J][\).:]\s+\S")
_MATH_MARKUP = re.compile(r"\\\[|\\\(|\\frac|\\sqrt|\\cdot|\$[^$\n]{1,80}\$")


def looks_multiple_choice(text: str) -> bool:
    return len(_MC_OPTION.findall(text)) >= 3 and not _MATH_MARKUP.search(text)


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
        self.length_clf = None  # N4 (legacy): direct needed-class classifier
        self.length_probs: dict | None = None  # N4: P(correct | x, class) per class (P3)
        self.length_tol = 0.03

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

    def fit_length_probs(self, texts: list[str], correct_by_class: dict[str, list[int]],
                         tol: float = 0.03) -> dict[str, float]:
        """Per-class correctness models. Predicted class = the shortest class whose predicted
        P(correct) is within `tol` of L3's. Averaging over many items removes the luck of
        single draws that biases a 'shortest class that happened to be right' target."""
        from sklearn.linear_model import LogisticRegression

        x = self.featurizer.transform(texts)
        self.length_probs = {}
        rates = {}
        for c, ys in correct_by_class.items():
            rates[c] = sum(ys) / len(ys)
            self.length_probs[c] = (LogisticRegression(max_iter=2000).fit(x, ys)
                                    if 0 < sum(ys) < len(ys) else float(rates[c]))
        self.length_tol = tol
        self.version = self.version + "+lenp"
        return rates

    def _length_from_probs(self, x) -> list[str]:
        assert self.length_probs is not None
        classes = sorted(self.length_probs)
        probs = {}
        for c in classes:
            m = self.length_probs[c]
            probs[c] = (m.predict_proba(x)[:, 1] if hasattr(m, "predict_proba")
                        else np.full(len(x), m))
        out = []
        for i in range(len(x)):
            top = probs[classes[-1]][i]
            out.append(next(c for c in classes if probs[c][i] >= top - self.length_tol))
        return out

    # -------------------------------------------------------------- predict
    def predict_many(self, texts: list[str]) -> list[Estimate]:
        x = self.featurizer.transform(texts)
        preds = np.stack([r.predict(x) for r in self.regs])
        mean, spread = preds.mean(0), preds.std(0) * self.resid_scale
        scale = 10.0 / self.k
        tasks = (self.task_clf.predict(x) if self.task_clf is not None
                 else [self.task_types[0] if self.task_types else "other"] * len(texts))
        if self.length_probs is not None:
            lengths = self._length_from_probs(x)
        elif self.length_clf is not None:
            lengths = list(self.length_clf.predict(x))
        else:
            lengths = [None] * len(texts)
        out = []
        for text, m, s, task, lc in zip(texts, mean, spread, tasks, lengths, strict=True):
            task = str(task)
            if task != "factual" and "factual" in self.task_types and looks_multiple_choice(text):
                task = "factual"  # D-090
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
                     "length_clf": self.length_clf, "length_probs": self.length_probs,
                     "length_tol": self.length_tol,
                     "embed_model": EMBED_MODEL}, path)

    @classmethod
    def load(cls, path: str | Path, featurizer: Featurizer | None = None) -> DifficultyEstimator:
        d = joblib.load(path)
        est = cls(featurizer)
        est.regs, est.task_clf, est.task_types = d["regs"], d["task_clf"], d["task_types"]
        est.k, est.version, est.resid_scale = d["k"], d["version"], d["resid_scale"]
        est.length_clf = d.get("length_clf")
        est.length_probs = d.get("length_probs")
        est.length_tol = d.get("length_tol", 0.03)
        return est
