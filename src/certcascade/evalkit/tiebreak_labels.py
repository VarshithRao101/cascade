"""Record local tie-break votes for the label matrix (D-089; free: local model only).

For every item whose two cheap answers disagree (the symmetric agreement pair, e.g. t1a/t1b),
the configured local voter answers the question; the vote's choice (which cheap answer it
agrees with, '' for no majority) goes into `tiebreak_labels`. Calibration replays these votes
(`attach_verdicts`), so the tie-break path is certified end to end like any other check.
Answers from the D-089 pilot DB (same model, same voter prompt) can be imported instead of
re-generated.
"""

from __future__ import annotations

import sqlite3
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime

from certcascade.core.types import ExecTask
from certcascade.evalkit.datasets import load_split
from certcascade.evalkit.matrix import TASK_OF_DATASET, active_datasets
from certcascade.evalkit.prompts import TEMPLATE_HASH
from certcascade.runtime import Runtime
from certcascade.verifiers.answers import answers_agree
from certcascade.verifiers.tiebreak import PROMPT_HASH, benchmark_messages, build_tiebreaker, choose


@dataclass
class TieSummary:
    pair: tuple[str, str]
    disagree: int = 0
    stored: int = 0
    imported: int = 0
    collected: int = 0
    missing: int = 0
    choices: dict[str, int] = field(default_factory=dict)


def agreement_pair(cfg) -> tuple[str, str] | None:
    """The first two cheap executors that each have an agreement verifier pointing at the
    other (e.g. agree-t1a and agree-t1b): the pair whose disagreement the voter settles."""
    partners = {v.executor for v in cfg.verifiers.verifiers if v.kind == "agreement"}
    order = [sm.id for _, sm in cfg.models.all_submodels()]
    cheap = [e for e in order if e in partners]
    return (cheap[0], cheap[1]) if len(cheap) >= 2 else None


def collect_tiebreak_labels(rt: Runtime, splits: list[str], collect: bool = True,
                            import_db: str | None = None, limit: int = 0) -> TieSummary:
    cfg = rt.cfg
    if cfg.models.tiebreak is None:
        raise RuntimeError("no `tiebreak:` model in models.yaml")
    model = cfg.models.tiebreak.model
    pair = agreement_pair(cfg)
    if pair is None:
        raise RuntimeError("no symmetric agreement pair (agree-<a> and agree-<b>) configured")
    a, b = pair
    summ = TieSummary(pair=pair)
    texts: dict[tuple[str, str], str] = {}
    for it, ex, text in rt.db.query(
            "SELECT item_id, executor_id, text FROM labels WHERE prompt_hash=? AND sample=0 "
            "AND executor_id IN (?,?)", (TEMPLATE_HASH, a, b)):
        texts[(it, ex)] = text or ""
    have = {r[0] for r in rt.db.query(
        "SELECT item_id FROM tiebreak_labels WHERE model=? AND prompt_hash=?",
        (model, PROMPT_HASH))}
    pilot: dict[str, str] = {}
    if import_db:
        src = sqlite3.connect(f"file:{import_db}?mode=ro", uri=True)
        pilot = {r[0]: r[1] for r in src.execute(
            "SELECT item_id, text FROM tb WHERE model=?", (model,))}
    tb = build_tiebreaker(cfg) if collect else None
    for split in splits:
        for ds, task_type in ((d, TASK_OF_DATASET[d]) for d in active_datasets()):
            for item in load_split(ds, split):
                ta, tb_ = texts.get((item.id, a)), texts.get((item.id, b))
                if ta is None or tb_ is None:
                    continue
                if answers_agree(task_type, ta, tb_, item.question) is True:
                    continue
                summ.disagree += 1
                if item.id in have:
                    summ.stored += 1
                    continue
                vote, cost, tin, tout, lat, ej, src_tag = None, 0.0, None, None, None, None, ""
                if item.id in pilot:
                    vote, src_tag = pilot[item.id], "import"
                elif tb is not None and (not limit or summ.collected < limit):
                    task = ExecTask(query_id=f"{item.id}|tb", messages=benchmark_messages(item),
                                    meta={"task_type": task_type}, max_tokens=2048)
                    try:
                        vote, cost, tin, tout, lat, ej = tb.answer(task, task.messages)
                        src_tag = "collect"
                    except Exception as e:  # noqa: BLE001 - leave it missing, retry next run
                        print(f"[tiebreak] {item.id}: {str(e)[:120]}", file=sys.stderr)
                if vote is None:
                    summ.missing += 1
                    continue
                c = choose(task_type, item.question, vote, ta, tb_)
                choice = {"a": a, "b": b}.get(c or "", "")
                rt.db.execute(
                    "INSERT OR REPLACE INTO tiebreak_labels VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (item.id, model, PROMPT_HASH, vote, choice, cost, tin, tout, lat, ej,
                     datetime.now(UTC).isoformat(timespec="milliseconds")))
                summ.choices[choice or "none"] = summ.choices.get(choice or "none", 0) + 1
                if src_tag == "import":
                    summ.imported += 1
                else:
                    summ.collected += 1
    return summ
