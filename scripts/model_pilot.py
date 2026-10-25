"""Free pilot to pick a non-MotAPI ladder: each candidate answers the same N items per dataset
(train split, our real prompts and graders). Prints accuracy, mean output tokens, latency.
Key NAMES only. Output: runs/model_pilot.json

  python scripts/model_pilot.py --per-ds 4
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from dotenv import dotenv_values

from certcascade.evalkit.datasets import load_split
from certcascade.evalkit.grading import grade
from certcascade.evalkit.prompts import build_messages as messages_for

ENV = dotenv_values(".env")
BASE = {"xkiro": ("https://api.xkiro.com/v1", "CASCADE_XKIRO_KEY"),
        "openrouter": ("https://openrouter.ai/api/v1", "CASCADE_OPENROUTER_KEY")}
CANDIDATES = [
    ("xkiro", "mistralai/ministral-3b"), ("xkiro", "mistralai/ministral-8b"),
    ("xkiro", "cohere/command-r7b-12-2024"), ("xkiro", "qwen/qwen3.7-flash:free"),
    ("xkiro", "mistralai/mistral-small-2603"), ("xkiro", "mistralai/mistral-medium-3.5"),
    ("xkiro", "qwen/qwen3.7-plus:free"), ("xkiro", "mistralai/mistral-large-4-0"),
    ("xkiro", "qwen/qwen3.8-max:free"), ("xkiro", "cohere/command-a-plus"),
]
DATASETS = ("gsm8k", "math500", "mmlu_pro", "humanevalplus", "mbppplus")


def ask(prov: str, model: str, msgs: list[dict]) -> tuple[str, int, float]:
    base, env = BASE[prov]
    t0 = time.time()
    for attempt in range(3):
        try:
            r = httpx.post(base + "/chat/completions", timeout=180,
                           headers={"Authorization": f"Bearer {ENV[env]}"},
                           json={"model": model, "messages": msgs, "max_tokens": 2048})
            d = r.json()
            if r.status_code == 200 and d.get("choices"):
                out = int((d.get("usage") or {}).get("completion_tokens") or 0)
                return d["choices"][0]["message"].get("content") or "", out, time.time() - t0
            if r.status_code in (429, 500, 502, 503):
                time.sleep(5 * (attempt + 1))
                continue
            return f"ERROR {r.status_code}", 0, time.time() - t0
        except httpx.HTTPError:
            time.sleep(5)
    return "ERROR retries", 0, time.time() - t0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-ds", type=int, default=4)
    a = ap.parse_args()
    items = [it for ds in DATASETS for it in load_split(ds, "train")[:a.per_ds]]
    res = {}
    for prov, model in CANDIDATES:
        def one(it, prov=prov, model=model):
            msgs = [m.model_dump() for m in messages_for(it)]
            text, out, dt = ask(prov, model, msgs)
            ok = False if text.startswith("ERROR") else grade(it, text)[0]
            return it.dataset, ok, out, dt, text.startswith("ERROR")
        with ThreadPoolExecutor(4) as pool:
            rows = list(pool.map(one, items))
        by = {ds: sum(r[1] for r in rows if r[0] == ds) for ds in DATASETS}
        acc = sum(r[1] for r in rows) / len(rows)
        res[f"{prov}:{model}"] = {"acc": acc, "by_dataset": by,
                                  "errors": sum(r[4] for r in rows),
                                  "mean_out": sum(r[2] for r in rows) / len(rows),
                                  "mean_s": sum(r[3] for r in rows) / len(rows)}
        print(f"{prov}:{model:<34} acc {acc:.0%}  {by}  err {res[f'{prov}:{model}']['errors']}"
              f"  out {res[f'{prov}:{model}']['mean_out']:.0f}tok  "
              f"{res[f'{prov}:{model}']['mean_s']:.1f}s", flush=True)
    Path("runs/model_pilot.json").write_text(json.dumps(res, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
