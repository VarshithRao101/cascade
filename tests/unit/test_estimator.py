import numpy as np

from certcascade.estimator import DifficultyEstimator, ordinal_target
from certcascade.estimator.features import handcrafted


class StubFeaturizer:
    """Deterministic 2-D features: 'hardness' = number of '!' in the text."""

    def transform(self, texts):
        return np.array([[t.count("!"), len(t) / 100, float(t.startswith("solve"))]
                         for t in texts], dtype=np.float32)

    def save(self):
        pass


def _data(n=300):
    rng = np.random.default_rng(0)
    texts, targets, tasks = [], [], []
    for i in range(n):
        h = int(rng.integers(0, 4))
        texts.append(("solve " if i % 2 else "code ") + "!" * h + f" #{i}")
        targets.append(h)  # perfectly ordinal in the feature
        tasks.append("math" if i % 2 else "code")
    return texts, targets, tasks


def test_ordinal_target():
    assert ordinal_target([1, 1, 1]) == 0
    assert ordinal_target([0, 1, 1]) == 1
    assert ordinal_target([0, 0, 1]) == 2
    assert ordinal_target([0, 0, 0]) == 3


def test_fit_predict_monotone_and_bounded():
    est = DifficultyEstimator(StubFeaturizer())
    t, y, k = _data()
    est.fit(t, y, k, k=3)
    s = [est.predict("solve " + "!" * h).score for h in range(4)]
    assert s == sorted(s) and s[0] >= 0 and s[-1] <= 10
    e = est.predict("solve !!")
    assert e.task_type == "math" and e.verifiable and e.uncertainty >= 0


def test_severity_rule():
    est = DifficultyEstimator(StubFeaturizer())
    est.fit(*_data()[:3], k=3)
    assert est.predict("what dosage of ibuprofen is safe?").severity > 0.5
    assert est.predict("what is 2+2?").severity < 0.5


def test_save_load_roundtrip(tmp_path):
    est = DifficultyEstimator(StubFeaturizer())
    est.fit(*_data()[:3], k=3)
    est.save(tmp_path / "e.joblib")
    est2 = DifficultyEstimator.load(tmp_path / "e.joblib", StubFeaturizer())
    assert est2.version == est.version
    assert est2.predict("solve !!!").score == est.predict("solve !!!").score


def test_handcrafted_flags():
    f = handcrafted("```python\ndef f(): return 1\n```")
    assert f[2] == 1.0
    assert handcrafted("Q?\nA. x\nB. y")[5] == 1.0


def test_length_probs_pick_shortest_adequate_class():
    est = DifficultyEstimator(StubFeaturizer())
    t, y, k = _data()
    est.fit(t, y, k, k=3)
    # '!' count = needed class index: correct iff class >= needed
    cbc = {c: [int(j >= tx.count("!")) for tx in t] for j, c in enumerate(["L0", "L1", "L2", "L3"])}
    est.fit_length_probs(t, cbc, tol=0.10)
    assert est.predict("solve").length_class == "L0"
    assert est.predict("solve !!!").length_class in ("L2", "L3")
