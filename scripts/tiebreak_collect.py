"""Collect a LOCAL model's answers on the items where the two cheap models disagree (D-089 pilot).

The local model (Ollama on this laptop's GPU) is a free third vote: if it agrees with one of the
two cheap answers, that answer wins by majority; otherwise the item escalates as before. This
script only collects answers (no paid calls, nothing is written to the label database): it
writes runs/tiebreak.db, resumable. The model name is an argument, never hard-coded.

Usage: python scripts/tiebreak_collect.py --model <ollama tag> [--items runs/tiebreak_items.json]
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path

from certcascade.config.schema import ProviderConfig, SubModelConfig
from certcascade.core.types import ExecTask, Message
from certcascade.evalkit.datasets import load_split
from certcascade.evalkit.grading import grade
from certcascade.evalkit.prompts import FORMAT
from certcascade.executors.api_llm import LiteLLMExecutor
from certcascade.pipeline.execution import execute_with_guard

ORDER = ["validation", "calibration", "audit", "train"]  # most useful first
# A small model must be allowed to reason: the shared "shortest form" pre-prompt makes it
# answer without working and score far lower (3 of 3 wrong in the smoke test, 2026-10-06).
REASON = "Work through the problem step by step, briefly, then finish as instructed. "


def messages(it) -> list[Message]:
    return [Message(role="system", content=REASON + FORMAT[it.grading]),
            Message(role="user", content=it.question)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="Ollama model tag")
    ap.add_argument("--items", default="runs/tiebreak_items.json")
    ap.add_argument("--db", default="runs/tiebreak.db")
    ap.add_argument("--base-url", default="http://127.0.0.1:11434")
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()

    todo = json.loads(Path(a.items).read_text(encoding="utf-8"))
    todo.sort(key=lambda r: (ORDER.index(r["split"]), r["id"]))
    db = sqlite3.connect(a.db)
    db.execute("""CREATE TABLE IF NOT EXISTS tb (item_id TEXT, model TEXT, split TEXT, family TEXT,
        text TEXT, extracted TEXT, correct INTEGER, tokens_in INTEGER, tokens_out INTEGER,
        latency_ms REAL, finish_reason TEXT, PRIMARY KEY (item_id, model))""")
    done = {r[0] for r in db.execute("SELECT item_id FROM tb WHERE model=?", (a.model,))}
    prov = ProviderConfig(kind="ollama", base_url=a.base_url)
    ex = LiteLLMExecutor(SubModelConfig(id="tb", provider="local", model=a.model, ctx=8192,
                                        family="local", temperature=0.0, timeout_s=600.0), prov)
    items: dict[tuple[str, str], object] = {}
    n = 0
    for r in todo:
        if r["id"] in done:
            continue
        key = (r["dataset"], r["split"])
        if key not in items:
            items[key] = {it.id: it for it in load_split(*key)}
        it = items[key][r["id"]]
        t0 = time.time()
        task = ExecTask(query_id=f"{it.id}|tb", messages=messages(it), meta={},
                        max_tokens=a.max_tokens)
        try:
            res, rounds = execute_with_guard(ex, task)
        except Exception as e:  # noqa: BLE001 - keep going; the item is retried next run
            print(f"[tiebreak] {it.id}: {str(e)[:120]}", file=sys.stderr, flush=True)
            continue
        ok, extracted = grade(it, res.text)
        db.execute("INSERT OR REPLACE INTO tb VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   (it.id, a.model, r["split"], r["family"], res.text, extracted, int(ok),
                    sum(x.tokens_in for x in rounds), sum(x.tokens_out for x in rounds),
                    sum(x.latency_ms for x in rounds), rounds[-1].finish_reason))
        db.commit()
        n += 1
        print(f"[tiebreak] {n}/{len(todo) - len(done)} {it.id} ok={ok} {time.time() - t0:.0f}s",
              flush=True)
        if a.limit and n >= a.limit:
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
