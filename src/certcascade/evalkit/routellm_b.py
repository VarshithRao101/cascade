"""Baseline B: RouteLLM (LMSYS, Apache-2.0) as an external router (docs/11 §4).

We use RouteLLM's own BERTRouter class and its released checkpoint unchanged; its score is
the predicted strong-model win rate for a prompt. RouteLLM's best-known router ('mf') needs
OpenAI embeddings (text-embedding-3-small); it can be added if the owner's provider serves
OpenAI-compatible embeddings (docs/19). The BERT router runs locally on CPU.

RouteLLM instantiates an OpenAI client at import time even for routers that never call it,
so a placeholder value is set *only* for the import and removed afterwards; no request is
ever made with it.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from certcascade.evalkit.datasets import Item

CHECKPOINT = "routellm/bert_gpt4_augmented"
CACHE = Path("data/router_scores/routellm_bert.json")


def _load_router():
    placeholder_set = "OPENAI_API_KEY" not in os.environ
    if placeholder_set:
        os.environ["OPENAI_API_KEY"] = "unused-placeholder-routellm-import"
    try:
        from routellm.routers.routers import BERTRouter
    finally:
        if placeholder_set:
            os.environ.pop("OPENAI_API_KEY", None)
    return BERTRouter(checkpoint_path=CHECKPOINT)


def score_items(items: list[Item], cache: Path = CACHE) -> dict[str, dict]:
    """Return {item_id: {"score": win_rate, "ms": router CPU ms}}, cached on disk."""
    data = json.loads(cache.read_text()) if cache.exists() else {}
    todo = [it for it in items if it.id not in data]
    if todo:
        router = _load_router()
        for it in todo:
            t0 = time.perf_counter()
            s = float(router.calculate_strong_win_rate(it.question))
            data[it.id] = {"score": s, "ms": (time.perf_counter() - t0) * 1000}
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"_checkpoint": CHECKPOINT, **data}, indent=0,
                                    sort_keys=True))
    return {k: v for k, v in data.items() if not k.startswith("_")}
