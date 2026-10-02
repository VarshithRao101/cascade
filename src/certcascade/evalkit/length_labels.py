"""Length labels for N4: graded answers of each executor at each length class L0..L3.

Same guarantees as label collection (evalkit/labels.py): dry-run estimate + approval for
paid plans, resumable, frozen test split refused, every call in the ledger. The prompt for
class L is the benchmark template plus that class's instruction and max_tokens cap.
"""

from __future__ import annotations

import concurrent.futures as cf
import threading
from dataclasses import dataclass, field

from certcascade.concise.length_policy import CLASSES, MAX_TOKENS
from certcascade.core.errors import ExecutorError
from certcascade.core.ids import now_iso
from certcascade.core.types import CostRow, ExecTask
from certcascade.evalkit.datasets import Item
from certcascade.evalkit.estimate import PlanItem, check_approval, estimate
from certcascade.evalkit.grading import grade, reference_response
from certcascade.evalkit.mock_difficulty import latent_difficulty, needed_length
from certcascade.evalkit.prompts import build_messages, template_hash
from certcascade.ledger.costs import Pricer
from certcascade.pipeline.execution import execute_with_guard
from certcascade.runtime import Runtime

TASK_OF = {"numeric": "math", "math_expr": "math", "mc": "mc", "code_tests": "code"}


@dataclass
class LengthLabelSummary:
    run_id: str
    done: int = 0
    skipped: int = 0
    errors: int = 0
    cost_usd: float = 0.0
    accuracy: dict[str, float] = field(default_factory=dict)  # class -> accuracy
    tokens_out: dict[str, float] = field(default_factory=dict)  # class -> mean tokens


def collect_length_labels(rt: Runtime, items: list[tuple[str, Item]], executor_ids: list[str],
                          classes: tuple[str, ...] = CLASSES, approve: str | None = None,
                          workers: int = 4) -> LengthLabelSummary:
    if any(s == "test" for s, _ in items):
        raise ValueError("refusing to label the frozen test split")
    groups: dict[tuple[str, str], list[Item]] = {}
    for _, it in items:
        for ex in executor_ids:
            groups.setdefault((ex, it.grading), []).append(it)
    plan = [PlanItem(ex, TASK_OF[g], len(its) * len(classes),
                     sum(len(i.question) for i in its) / len(its))
            for (ex, g), its in sorted(groups.items())]
    check_approval(estimate(rt.cfg, plan), approve)
    rid = rt.pipeline.start_run(setup="LENGTH_LABEL", meta={"classes": list(classes)})
    have = {(r[0], r[1], r[2]) for r in rt.db.query(
        "SELECT item_id, executor_id, length_class FROM length_labels")}
    jobs = [(s, it, ex, lc) for s, it in items for ex in executor_ids for lc in classes
            if (it.id, ex, lc) not in have]
    summ = LengthLabelSummary(rid, skipped=len(items) * len(executor_ids) * len(classes)
                              - len(jobs))
    pricer = Pricer(rt.cfg.prices)
    lock = threading.Lock()

    def one(job) -> None:
        split, it, ex_id, lc = job
        meta = {"answer": reference_response(it), "difficulty": latent_difficulty(it),
                "length_class": lc, "needed_length": needed_length(it)}  # mock-only hints
        task = ExecTask(query_id=f"{it.id}|{ex_id}", messages=build_messages(it, lc),
                        meta=meta, max_tokens=MAX_TOKENS[lc])
        try:
            res, rounds = execute_with_guard(rt.pipeline.executors[ex_id], task)
        except ExecutorError:
            with lock:
                summ.errors += 1
            return
        ok, _ = grade(it, res.text)
        costs = [pricer.cost(ex_id, r.tokens_in, r.tokens_out, r.cached_tokens) for r in rounds]
        th = template_hash(lc)
        rt.ledger.write([CostRow(
            run_id=rid, query_id=f"{task.query_id}|{lc}", stage="LENGTH_LABEL",
            component="length_label_collection", cost_term="generation", executor_id=ex_id,
            tokens_in=r.tokens_in, tokens_out=r.tokens_out, cached_tokens=r.cached_tokens,
            cost_usd=c, latency_ms=r.latency_ms, price_version=pricer.version, prompt_hash=th)
            for r, c in zip(rounds, costs, strict=True)])
        rt.db.execute("INSERT OR REPLACE INTO length_labels VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (it.id, it.dataset, split, ex_id, lc, th, int(ok), res.tokens_out,
                       sum(costs), rid, now_iso()))
        with lock:
            summ.done += 1
            summ.cost_usd += sum(costs)

    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(one, jobs))
    rt.pipeline.finish_run()
    for r in rt.db.query("SELECT length_class, AVG(correct), AVG(tokens_out) FROM length_labels "
                         "GROUP BY length_class ORDER BY length_class"):
        summ.accuracy[r[0]] = float(r[1])
        summ.tokens_out[r[0]] = float(r[2])
    return summ
