"""Replay the certified N1 policy with a free local tie-breaker (D-089 pilot, offline, free).

Baseline: the policy of the given world (verify-and-escalate; a failed cheap check escalates).
Tie-break: when the entry check fails and the local model's answer agrees with EXACTLY ONE of
the two cheap answers, that cheap answer is delivered (2-of-3 majority) instead of escalating.
Reports, per split: accuracy, $/1k (local model = $0 API cost; GPU seconds reported separately),
G-rel excess vs strong-only with a Clopper-Pearson upper bound, escalation rate.
Usage: python scripts/tiebreak_eval.py --config-dir runs/snap_20261006b/config --model qwen2.5:3b
"""

from __future__ import annotations

import argparse
import collections
import sqlite3
from pathlib import Path

from scipy.stats import beta as B

from certcascade.calibration.fit import simulate
from certcascade.calibration.n1 import attach_verdicts
from certcascade.estimator import DifficultyEstimator, ordinal_target
from certcascade.estimator.features import Featurizer
from certcascade.evalkit.calibrate_run import to_points
from certcascade.evalkit.matrix import executor_order, load_matrix, load_verifier_matrix
from certcascade.router.policy import CalibratedPolicy
from certcascade.runtime import build_runtime
from certcascade.verifiers.answers import answers_agree

FAM = {"gsm8k": "math", "math500": "math", "mmlu_pro": "factual", "humanevalplus": "code",
       "mbppplus": "code"}


def ucb(k: int, n: int, a: float = 0.05) -> float:
    return 1.0 if k >= n else float(B.ppf(1 - a, k + 1, n - k))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config-dir", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--tb-db", default="runs/tiebreak.db")
    ap.add_argument("--splits", default="calibration,validation")
    ap.add_argument("--families", default="math,factual,code", help="families using tie-break")
    a = ap.parse_args()

    rt = build_runtime(a.config_dir)
    ex = executor_order(rt.cfg)
    art = Path(rt.cfg.settings.artifacts_dir)
    pol = CalibratedPolicy.load(art / "policy.json")
    est = DifficultyEstimator(Featurizer(art / "embeddings_cache.npz"))
    train = load_matrix(rt.db, ["train"], ex)
    est.fit([x.item.question for x in train],
            [ordinal_target([x.correct[e] for e in ex]) for x in train],
            [x.task_type for x in train], k=len(ex))
    vm = load_verifier_matrix(rt.db)
    tb = {r[0]: (r[1], r[2], r[3]) for r in sqlite3.connect(a.tb_db).execute(
        "SELECT item_id, text, correct, latency_ms FROM tb WHERE model=?", (a.model,))}
    texts: dict[tuple[str, str], str] = {}
    for it, e, t in rt.db.execute("SELECT item_id, executor_id, text FROM labels "
                                  "WHERE executor_id IN ('t1a','t1b')"):
        texts[(it, e)] = t
    questions: dict[str, str] = {}

    for split in a.splits.split(","):
        mat = load_matrix(rt.db, [split], ex)
        for x in mat:
            questions.setdefault(x.item.id, x.item.question)
        pts = to_points(est, mat)
        attach_verdicts(pts, vm)
        ds_of = {x.item.id: x.item.dataset for x in mat}
        S = collections.Counter()
        F: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0, 0])
        missing = 0
        for p in pts:
            tp = pol.for_task(p.task_type)
            strong = tp.executors[-1]
            o = simulate(p, tp)
            base_ex, base_cost = o.executor, o.cost
            new_ex, new_cost = base_ex, base_cost
            cheap_entry = tp.executors[o.entry] in ("t1a", "t1b")
            use_fam = FAM[ds_of[p.item_id]] in a.families.split(",")
            if o.escalations > 0 and base_ex == strong and cheap_entry and use_fam:
                if p.item_id not in tb:
                    missing += 1
                else:
                    lt = tb[p.item_id][0]
                    q = questions[p.item_id]
                    fam = FAM[ds_of[p.item_id]]
                    agree = {e: answers_agree(fam, lt, texts.get((p.item_id, e), ""), q) is True
                             for e in ("t1a", "t1b")}
                    if sum(agree.values()) == 1:
                        win = "t1a" if agree["t1a"] else "t1b"
                        new_ex, new_cost = win, base_cost - p.cost[strong]
                        S["tiebreak_used"] += 1
                        S["tiebreak_right"] += p.correct[win]
                        S["strong_right_there"] += p.correct[strong]
                        f_ = F[fam]
                        f_[0] += 1
                        f_[1] += p.correct[win]
                        f_[2] += p.correct[strong]
                    S["gpu_s"] += tb[p.item_id][2] / 1000
            for tag, e, c in (("base", base_ex, base_cost), ("tb", new_ex, new_cost)):
                S[f"{tag}_ok"] += p.correct[e]
                S[f"{tag}_cost"] += c
                S[f"{tag}_excess"] += int(not p.correct[e] and p.correct[strong])
                S[f"{tag}_strong"] += int(e == strong)
            S["n"] += 1
            S["strong_ok"] += p.correct[strong]
            S["strong_cost"] += p.cost[strong]
        n = S["n"]
        print(f"\n== {split} (n={n}; tie-break answers missing for {missing} escalated items)")
        print("| Method | accuracy | $/1k | excess vs strong (95% UCB) | answered by strongest |")
        print("|---|---|---|---|---|")
        print(f"| strong-only | {S['strong_ok'] / n:.1%} | "
              f"{1000 * S['strong_cost'] / n:.3f} | 0 | 100% |")
        for tag, name in (("base", "N1 (current)"), ("tb", "N1 + local tie-break")):
            print(f"| {name} | {S[tag + '_ok'] / n:.1%} | {1000 * S[tag + '_cost'] / n:.3f} | "
                  f"{S[tag + '_excess'] / n:.1%} ({ucb(S[tag + '_excess'], n):.1%}) | "
                  f"{S[tag + '_strong'] / n:.0%} |")
        u = S["tiebreak_used"]
        if u:
            print(f"tie-break decided {u} items: majority answer right {S['tiebreak_right']}/{u}, "
                  f"strongest right on the same items {S['strong_right_there']}/{u}; "
                  f"local GPU time {S['gpu_s']:.0f}s")
            for fam, (k, r, sr) in sorted(F.items()):
                print(f"  {fam}: decided {k}, majority right {r}, strongest right {sr}")
    rt.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
