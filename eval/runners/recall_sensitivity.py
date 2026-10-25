"""D-106 sensitivity (free, real recorded answers): how the probe interval changes the size of
the uncertified window, the recall load and the cost, for each real swap.

    python eval/runners/recall_sensitivity.py [--config-dir runs/snap_20261016/config]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from certcascade.calibration.n1 import attach_verdicts
from certcascade.estimator import DifficultyEstimator
from certcascade.estimator.features import Featurizer
from certcascade.evalkit.calibrate_run import to_points
from certcascade.evalkit.matrix import executor_order, load_matrix, load_verifier_matrix
from certcascade.evalkit.n5_real import recall_stream
from certcascade.router.policy import CalibratedPolicy
from certcascade.runtime import build_runtime

SWAPS = [("t1a", "t1b"), ("t2a", "t1b"), ("t1b", "t1a"), ("t2a", "t1a")]
INTERVALS = [50, 100, 200, 400, 800]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config-dir", default=None)
    a = ap.parse_args()
    rt = build_runtime(a.config_dir)
    art = Path(rt.cfg.settings.artifacts_dir)
    feat = Featurizer(art / "embeddings_cache.npz")
    est = DifficultyEstimator.load(art / "estimator.joblib", feat)
    pol = CalibratedPolicy.load(art / "policy.json")
    ex = executor_order(rt.cfg)
    val = to_points(est, load_matrix(rt.db, ["validation"], ex))
    attach_verdicts(val, load_verifier_matrix(rt.db))
    print("| Swap | probe every | answers in window | wrong in window | revoked | caught | "
          "left | recall $ |")
    print("|---|---|---|---|---|---|---|---|")
    for old, new in SWAPS:
        for every in INTERVALS:
            r = recall_stream(pol, val, old, new, ex[-1], probe_every=every)
            print(f"| {old} <- {new} | {every} | {r.delivered_window} | {r.wrong_window} | "
                  f"{r.revoked} | {r.caught} | {r.wrong_after} | {r.recall_cost:.3f} |")
    rt.close()


if __name__ == "__main__":
    main()
