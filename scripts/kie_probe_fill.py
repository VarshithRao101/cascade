"""D-096 billing probe: fill missing t2a labels ONE call at a time through kie.ai and read the
account balance before and after every call. Stops at once if a call costs more than
--max-credits (kie's list price for one answer is ~0.5-1.5 credits) or the balance would go
below --floor. Owner-approved per call budget; the key comes from .env by NAME only.

Usage: python scripts/kie_probe_fill.py --n 5 [--key-env CASCADE_KIE_KEY_2]
"""

from __future__ import annotations

import argparse
import sqlite3

import httpx

from certcascade.config.secrets import get_key
from certcascade.evalkit.datasets import load_split
from certcascade.evalkit.labels import collect_labels, plan_for
from certcascade.executors import api_llm
from certcascade.runtime import build_runtime

CREDIT_URL = "https://api.kie.ai/api/v1/chat/credit"
IMPORTANT = [("mmlu_pro", s) for s in ("validation", "calibration", "audit")] + \
    [("math500", "calibration")]


def balance(key: str) -> float:
    return float(httpx.get(CREDIT_URL, headers={"Authorization": f"Bearer {key}"},
                           timeout=30).json()["data"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--key-env", default="CASCADE_KIE_KEY_2")
    ap.add_argument("--config-dir", default="runs/kie_fill/config")
    ap.add_argument("--max-credits", type=float, default=3.0)
    ap.add_argument("--floor", type=float, default=5.0)
    a = ap.parse_args()
    rt = build_runtime(a.config_dir)  # loads .env
    key = get_key(a.key_env)
    api_llm.TRANSIENT = ()  # one paid attempt per item: a failed call is never re-sent
    db = sqlite3.connect(rt.cfg.settings.db_path)
    have = {r[0] for r in db.execute("SELECT item_id FROM labels WHERE executor_id='t2a'")}
    todo = [(sp, it) for ds, sp in IMPORTANT for it in load_split(ds, sp) if it.id not in have]
    print(f"missing important t2a items: {len(todo)}; probing {min(a.n, len(todo))}")
    b0 = balance(key)
    print(f"balance start: {b0:.2f}")
    for k, (sp, it) in enumerate(todo[:a.n], 1):
        if b0 < a.floor:
            print(f"STOP: balance {b0:.2f} below floor {a.floor}")
            return 1
        est = plan_for(rt, [(sp, it)], ["t2a"])
        s = collect_labels(rt, [(sp, it)], ["t2a"], approve=est.approval_code, workers=1)
        b1 = balance(key)
        row = db.execute("SELECT correct, tokens_in, tokens_out, cost_usd FROM labels "
                         "WHERE item_id=? AND executor_id='t2a'", (it.id,)).fetchone()
        print(f"{k}: {it.dataset}/{sp} done={s.done} err={s.errors} label={row} "
              f"charged={b0 - b1:.2f} credits (balance {b1:.2f})")
        if b0 - b1 > a.max_credits:
            print(f"STOP: one call charged {b0 - b1:.2f} credits > {a.max_credits}")
            return 1
        b0 = b1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
