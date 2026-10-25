"""D-112 REAL swap study: the provider replaced t1a (deepseek-v4-flash -> deepseek-v4.1-flash)
behind the same name. Old world = the certified snapshot (2026-10-16) and its labels; new world
= runs/swap41 (t1a's real v4.1 answers + the unchanged t1b/t2a/t3a labels, verifier verdicts
recomputed offline, so agree-t1a now checks t1b against the NEW t1a).

Reports, per evaluation split (G-rel excess, eps/delta from the certified policy):
  before swap      certified policy on the old answers
  static           same policy, new answers (what an unaware cascade serves)
  N5 fail-safe     the cells the live detector revoked (t1a + cells verified by t1a) serve
                   one tier up until recertified
  N5 + recert      carry-over recertification: thresholds re-certified on the NEW calibration
                   answers (ladders and estimator unchanged)
  N6 transfer      zero-label per-family transfer (D-102)
plus the recertification label bill: carry-over (changed answers only) vs full relabel.

  python eval/runners/real_swap.py [--split validation|test]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from certcascade.calibration.fit import calibrate, simulate
from certcascade.calibration.n1 import attach_verdicts
from certcascade.certificate.recert import equivalent
from certcascade.estimator import DifficultyEstimator
from certcascade.estimator.features import Featurizer
from certcascade.evalkit.calibrate_run import to_points
from certcascade.evalkit.matrix import executor_order, load_matrix, load_verifier_matrix
from certcascade.evalkit.n5_real import transfer_certificate
from certcascade.evalkit.prompts import TEMPLATE_HASH
from certcascade.router.policy import CalibratedPolicy
from certcascade.runtime import build_runtime
from certcascade.storage.db import Database

OLD_CFG = "runs/snap_20261016/config"
NEW_DB = "runs/swap41/cascade.db"
MAIN_DB = "runs/cascade.db"  # old-world test labels (the snapshot predates the test run)
OLD = "t1a"
# executors whose cells the live detector revoked: t1a (model) + t1b (verified by agree-t1a)
REVOKED = {"t1a", "t1b"}
TEST_SETS = ["gsm8k", "math500", "humanevalplus", "mbppplus"]


def replay(points, policy: CalibratedPolicy, revoked_all: set[str], strongest: str,
           kept: set[str] = frozenset()):
    """(excess error, $/1k q, share moved by the fail-safe); fail-safe = next executor above
    every revoked one. Families in `kept` (N6 transfer) keep their cells."""
    k = cost = hit = 0.0
    for p in points:
        tp = policy.for_task(p.task_type)
        revoked = set() if tp is not None and tp.task_type in kept else revoked_all
        if tp is None:
            ex, c = strongest, p.cost[strongest]
        else:
            i = tp.route(p.score, p.uncertainty)[0]
            if tp.executors[i] in revoked:
                hit += 1
                while i < len(tp.executors) - 1 and tp.executors[i] in revoked:
                    i += 1
            if tp.verify:
                o = simulate(p, tp, entry=i)
                ex, c = o.executor, o.cost
                if revoked and ex in revoked:  # an escalation path cannot end on a revoked
                    ex, c = strongest, c + p.cost[strongest]  # executor's cell either
            else:
                ex, c = tp.executors[i], p.cost[tp.executors[i]]
        k += int(not p.correct[ex] and p.correct[strongest])
        cost += c
    n = max(1, len(points))
    return k / n, cost / n * 1000, hit / n


def points(db: Database, est, ex, split: str, fill=frozenset(), datasets=None):
    pts = to_points(est, load_matrix(db, [split], ex, datasets=datasets, fill=fill))
    attach_verdicts(pts, load_verifier_matrix(db))
    return pts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="validation", choices=["validation", "test"])
    a = ap.parse_args()
    rt = build_runtime(OLD_CFG)
    art = Path(rt.cfg.settings.artifacts_dir)
    feat = Featurizer(art / "embeddings_cache.npz")
    est = DifficultyEstimator.load(art / "estimator.joblib", feat)
    pol = CalibratedPolicy.load(art / "policy.json")
    ex = executor_order(rt.cfg)
    strongest = ex[-1]
    m = pol.meta
    new_db, main_db = Database(NEW_DB), Database(MAIN_DB)

    train = points(rt.db, est, ex, "train")
    cal_old, cal_new = points(rt.db, est, ex, "calibration"), points(new_db, est, ex,
                                                                      "calibration")
    if a.split == "test":
        fill = frozenset({"t2a"})  # no t2a test labels (provider down); ladders checked below
        ev_old = points(main_db, est, ex, "test", fill, TEST_SETS)
        ev_new = points(new_db, est, ex, "test", fill, TEST_SETS)
    else:
        ev_old, ev_new = points(rt.db, est, ex, "validation"), points(new_db, est, ex,
                                                                       "validation")
    feat.save()

    # answer changes on the calibration split (the carry-over relabel set)
    q = "SELECT item_id, text, correct FROM labels WHERE executor_id=? AND split=? " \
        "AND prompt_hash=? AND sample=0"
    old_t = {r[0]: (r[1], r[2]) for r in rt.db.query(q, (OLD, "calibration", TEMPLATE_HASH))}
    new_t = {r[0]: (r[1], r[2]) for r in new_db.query(q, (OLD, "calibration", TEMPLATE_HASH))}
    items = {p.item_id: p.item for p in load_matrix(rt.db, ["calibration"], ex)} \
        if hasattr(load_matrix(rt.db, ["calibration"], ex)[0], "item_id") else \
        {x.item.id: x.item for x in load_matrix(rt.db, ["calibration"], ex)}
    both = sorted(set(old_t) & set(new_t) & set(items))
    changed = {i for i in both if not equivalent(items[i], old_t[i][0] or "",
                                                 new_t[i][0] or "")}
    acc_old = sum(old_t[i][1] for i in both) / len(both)
    acc_new = sum(new_t[i][1] for i in both) / len(both)
    flips_wrong = sum(1 for i in both if old_t[i][1] and not new_t[i][1])
    flips_right = sum(1 for i in both if not old_t[i][1] and new_t[i][1])

    # carry-over recertification: thresholds re-certified on the new calibration answers;
    # the ladders/estimator stay (train = old points)
    recert = calibrate(train, cal_new, ex, m["epsilon"], m["delta"], m["guarantee"],
                       m["margin"], 100, pol.estimator_version, m.get("pairings") or {},
                       m.get("max_escalations", 2))
    transfer = transfer_certificate(pol, cal_old, OLD, changed)
    keep = {f for f, v in transfer.items() if v[3]}

    print(f"# Real swap study (D-112): {OLD} deepseek-v4-flash -> deepseek-v4.1-flash")
    print(f"eval split: {a.split}; n old={len(ev_old)} new={len(ev_new)}; "
          f"eps={m['epsilon']} delta={m['delta']}\n")
    print(f"t1a on {len(both)} calibration items: accuracy {acc_old:.1%} -> {acc_new:.1%}; "
          f"right->wrong {flips_wrong}, wrong->right {flips_right}; "
          f"answers changed (not provably equivalent) {len(changed)}\n")
    print("| Serving | excess vs strong | $/1k q | moved by fail-safe |")
    print("|---|---|---|---|")
    rows = [("before swap (old answers)", ev_old, pol, set()),
            ("static certificate (new answers)", ev_new, pol, set()),
            ("N5 fail-safe (revoked cells one tier up)", ev_new, pol, REVOKED),
            ("N5 + carry-over recert", ev_new, recert, set())]
    for name, pts, p, rev in rows:
        e, c, h = replay(pts, p, rev, strongest)
        print(f"| {name} | {e:.2%} | {c:.4f} | {h:.1%} |")
    e, c, h = replay(ev_new, pol, REVOKED, strongest, keep)
    print(f"| N6 transfer (kept families: {sorted(keep) or 'none'}) | {e:.2%} | {c:.4f} | "
          f"{h:.1%} |")
    print("\nN6 per family (k_old, changed reaching t1a, n, kept):", transfer)
    print(f"recert certified families: {sorted(f for f, t in recert.tasks.items() if t.certified)}")
    print(f"\nRecertification labels: carry-over {len(changed)} vs full relabel {len(both)} "
          f"({1 - len(changed) / len(both):.0%} fewer)")
    rt.close()


if __name__ == "__main__":
    main()
