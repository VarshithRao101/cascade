"""Label collection: run every executor on every (non-test) item and grade it (docs/11 §3).

The resulting label matrix is the raw material for the estimator (P2), calibration and
certificates (P2+), verifier audits (P4) and baselines (P1). Properties:
- dry-run estimate first; paid plans need the exact approval code (evalkit/estimate.py);
- resumable: (item, executor, prompt template, sample) already labeled is skipped;
- the test split is refused unless explicitly allowed (it stays frozen for final numbers);
- every call is also a ledger row (stage LABEL), so labeling cost is fully accounted.
"""

from __future__ import annotations

import concurrent.futures as cf
import threading
from dataclasses import dataclass, field

from certcascade.core.errors import ExecutorError, QuotaExhaustedError
from certcascade.core.ids import now_iso
from certcascade.core.types import CostRow, ExecTask
from certcascade.evalkit.datasets import HARD, Item
from certcascade.evalkit.estimate import Estimate, PlanItem, check_approval, estimate
from certcascade.evalkit.grading import grade, reference_response
from certcascade.evalkit.mock_difficulty import latent_difficulty
from certcascade.evalkit.prompts import TEMPLATE_HASH, build_messages
from certcascade.ledger.costs import Pricer
from certcascade.pipeline.execution import execute_with_guard
from certcascade.runtime import Runtime

MAX_CONSECUTIVE_FAILURES = 25
LABEL_MAX_TOKENS_HARD = 8192  # D-120: olympiad/contest answers need room to reason


@dataclass
class LabelSummary:
    run_id: str
    planned: int = 0
    skipped_existing: int = 0
    done: int = 0
    errors: int = 0
    cost_usd: float = 0.0
    accuracy: dict[str, dict[str, float]] = field(default_factory=dict)  # exec -> ds -> acc
    error_samples: list[str] = field(default_factory=list)
    quota_exhausted: str | None = None  # key env name whose quota ran out
    circuit_open: bool = False  # stopped after MAX_CONSECUTIVE_FAILURES errors in a row
    not_started: int = 0  # jobs skipped after the job was aborted


def plan_for(rt: Runtime, items: list[tuple[str, Item]], executor_ids: list[str]) -> Estimate:
    groups: dict[tuple[str, str], list[Item]] = {}
    for _, it in items:
        for ex in executor_ids:
            groups.setdefault((ex, it.grading + ("|hard" if it.dataset in HARD else "")),
                              []).append(it)
    task_of = {"numeric": "math", "math_expr": "math", "mc": "mc", "code_tests": "code",
               "code_io": "code"}
    plan = [PlanItem(ex, task_of[g.split("|")[0]] + ("_hard" if g.endswith("|hard") else ""),
                     len(its), sum(len(i.question) for i in its) / len(its))
            for (ex, g), its in sorted(groups.items())]
    return estimate(rt.cfg, plan)


def _existing(rt: Runtime) -> set[tuple[str, str]]:
    rows = rt.db.query("SELECT item_id, executor_id FROM labels WHERE prompt_hash=? AND sample=0",
                       (TEMPLATE_HASH,))
    return {(r[0], r[1]) for r in rows}


def order_jobs(jobs: list[tuple[str, Item, str]],
               started_items: set[str]) -> list[tuple[str, Item, str]]:
    """Order label jobs so that ANY prefix is a usable, balanced matrix (D-072): half-done
    items (an item helps calibration only when every executor has answered it) alternate with
    new items taken round-robin over (dataset, split); an item's jobs stay together. A run
    cut short by quota then still covers every task family and keeps every model busy."""
    by_item: dict[str, list[tuple[str, Item, str]]] = {}
    for j in jobs:
        by_item.setdefault(j[1].id, []).append(j)
    first = [js for iid, js in by_item.items() if iid in started_items]
    groups: dict[tuple[str, str], list[list[tuple[str, Item, str]]]] = {}
    for iid, js in by_item.items():
        if iid not in started_items:
            groups.setdefault((js[0][1].dataset, js[0][0]), []).append(js)
    # Half-done items form one extra queue that is served every other turn: they still finish
    # early, but the run never hammers a single model (measured: finishing them first sent
    # all 40 workers to t2a only, which the provider throttled to 7-20 min per call).
    # Certification data first (D-078): calibration/audit/validation items are round-robined
    # before any train item, so a run cut short still certifies every family; train items
    # (estimator only) follow.
    rank = {"calibration": 0, "validation": 1, "audit": 2}
    tiers = [[q for (ds, sp), q in groups.items() if (rank.get(sp, 3) < 3) == (t == 0)]
             for t in (0, 1)]
    rr = tiers[0] or tiers[1]
    rest = tiers[1] if tiers[0] else []
    out: list[tuple[str, Item, str]] = []
    i = fi = 0
    while fi < len(first) or any(rr) or any(rest):
        if not any(rr) and any(rest):
            rr, rest, i = rest, [], 0
        if fi < len(first):
            out.extend(first[fi])
            fi += 1
        for _ in range(len(rr)):
            q = rr[i % len(rr)]
            i += 1
            if q:
                out.extend(q.pop(0))
                break
    return out


def collect_labels(rt: Runtime, items: list[tuple[str, Item]], executor_ids: list[str],
                   approve: str | None = None, workers: int = 4,
                   allow_test: bool = False) -> LabelSummary:
    """`items` is a list of (split, Item)."""
    if not allow_test and any(s == "test" for s, _ in items):
        raise ValueError("refusing to label the frozen test split (use allow_test only for "
                         "final evaluation runs approved by the owner)")
    est = plan_for(rt, items, executor_ids)
    check_approval(est, approve)  # raises ApprovalRequired for unapproved paid plans
    rid = rt.pipeline.start_run(setup="LABEL", meta={"labels": True, "n_items": len(items),
                                                    "executors": executor_ids,
                                                    "estimate_usd": est.total_usd,
                                                    "template_hash": TEMPLATE_HASH})
    pricer = Pricer(rt.cfg.prices)
    have = _existing(rt)
    jobs = order_jobs([(s, it, ex) for s, it in items for ex in executor_ids
                       if (it.id, ex) not in have], {i for i, _ in have})
    summ = LabelSummary(run_id=rid, planned=len(items) * len(executor_ids),
                        skipped_existing=len(items) * len(executor_ids) - len(jobs))
    lock = threading.Lock()
    store_text = rt.cfg.settings.log_content
    abort = threading.Event()  # quota exhausted or too many consecutive failures
    streak = {"fails": 0}

    def one(job: tuple[str, Item, str]) -> None:
        if abort.is_set():
            with lock:
                summ.not_started += 1
            return
        split, it, ex_id = job
        ex = rt.pipeline.executors[ex_id]
        # Mock-only hints (gold + SYNTHETIC difficulty); real executors ignore meta.
        meta = {"answer": reference_response(it), "difficulty": latent_difficulty(it)}
        task = ExecTask(query_id=f"{it.id}|{ex_id}", messages=build_messages(it), meta=meta,
                        max_tokens=LABEL_MAX_TOKENS_HARD if it.dataset in HARD else 2048)
        try:
            res, rounds = execute_with_guard(ex, task)
        except QuotaExhaustedError as e:
            with lock:
                summ.errors += 1
                summ.quota_exhausted = e.key_env or "unknown key"
                summ.error_samples.append(str(e)[:300])
            abort.set()  # stop: retrying or continuing only burns requests
            return
        except ExecutorError as e:
            with lock:
                summ.errors += 1
                streak["fails"] += 1
                if len(summ.error_samples) < 5:
                    summ.error_samples.append(str(e)[:200])
                if streak["fails"] >= MAX_CONSECUTIVE_FAILURES:
                    summ.circuit_open = True
                    abort.set()
            return
        with lock:
            streak["fails"] = 0
        ok, extracted = grade(it, res.text)
        costs = [pricer.cost(ex_id, r.tokens_in, r.tokens_out, r.cached_tokens) for r in rounds]
        rt.ledger.write([CostRow(
            run_id=rid, query_id=task.query_id, stage="LABEL", component="label_collection",
            cost_term="generation", executor_id=ex_id, model_fingerprint=r.model_fingerprint,
            tokens_in=r.tokens_in, tokens_out=r.tokens_out, cached_tokens=r.cached_tokens,
            cost_usd=c, latency_ms=r.latency_ms, price_version=pricer.version,
            prompt_hash=TEMPLATE_HASH, extra={"round": i, "finish_reason": r.finish_reason})
            for i, (r, c) in enumerate(zip(rounds, costs, strict=True))])
        rt.db.execute(
            "INSERT OR REPLACE INTO labels VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (it.id, it.dataset, split, ex_id, res.model_fingerprint, TEMPLATE_HASH, 0,
             res.text if store_text else "", extracted, int(ok), res.tokens_in, res.tokens_out,
             res.cached_tokens, sum(costs), res.latency_ms, res.finish_reason, len(rounds), rid,
             now_iso()))
        with lock:
            summ.done += 1
            summ.cost_usd += sum(costs)

    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(one, jobs))
    rt.pipeline.finish_run()
    for r in rt.db.query(
            "SELECT executor_id, dataset, AVG(correct) FROM labels WHERE prompt_hash=? "
            "GROUP BY executor_id, dataset", (TEMPLATE_HASH,)):
        summ.accuracy.setdefault(r[0], {})[r[1]] = float(r[2])
    return summ
