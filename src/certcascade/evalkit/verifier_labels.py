"""Verifier labels (P4, N1): run every verifier on every labeled answer in the matrix.

These verdicts, joined with the correctness labels, give
  - the blind-spot audits β(e,v,b) = P(pass | wrong), φ(e,v,b) = P(fail | correct) on the
    audit split (calibration/audits.py), and
  - the end-to-end N1 certification of generator -> verifier -> accept/escalate on the
    calibration split (calibration/n1.py).
Per kind:
  mock        the mock verifier on the stored mock answer (gold + SYNTHETIC difficulty hints)
  agreement   computed OFFLINE from the matrix: the partner executor's own labeled answer to
              the same item is the "second solve"; its recorded cost is the check's cost.
              Not stored when the partner IS the generator (that is not a second opinion).
  code_tests, sympy   run locally (free); NA rows for task types they cannot check
  judge       paid model calls: dry-run estimate + approval code, ledger rows (stage VLABEL)
Resumable: (item, executor, verifier, template) already present is skipped.
"""

from __future__ import annotations

import concurrent.futures as cf
import threading
from dataclasses import dataclass, field

from certcascade.core.ids import now_iso
from certcascade.core.types import CostRow, ExecResult, ExecTask, VerifierResult
from certcascade.evalkit.datasets import Item, load_split
from certcascade.evalkit.estimate import Estimate, PlanItem, check_approval, estimate
from certcascade.evalkit.grading import reference_response
from certcascade.evalkit.matrix import active_datasets
from certcascade.evalkit.mock_difficulty import latent_difficulty
from certcascade.evalkit.prompts import TEMPLATE_HASH, build_messages
from certcascade.runtime import Runtime
from certcascade.verifiers.answers import answers_agree
from certcascade.verifiers.judge import JUDGE_SYSTEM

LOCAL_SCOPE = {"code_tests": {"code"}, "sympy": {"math"}}


@dataclass
class VLabelSummary:
    run_id: str = ""
    done: int = 0
    skipped_existing: int = 0
    errors: int = 0
    cost_usd: float = 0.0
    pass_rates: dict[str, dict[str, float]] = field(default_factory=dict)  # v -> {wrong,right}
    error_samples: list[str] = field(default_factory=list)


@dataclass
class _Label:
    split: str
    item: Item
    executor_id: str
    text: str
    correct: int
    cost: float
    tokens_in: int
    tokens_out: int


def load_labeled(rt: Runtime, splits: list[str], datasets: list[str] | None = None,
                 data_dir: str = "data",
                 items: list[tuple[str, Item]] | None = None) -> list[_Label]:
    """Labeled answers for the given splits (or for explicit (split, Item) pairs)."""
    rows = rt.db.query(
        "SELECT item_id, executor_id, text, correct, cost_usd, tokens_in, tokens_out "
        "FROM labels WHERE prompt_hash=? AND sample=0", (TEMPLATE_HASH,))
    by_item: dict[str, list] = {}
    for r in rows:
        by_item.setdefault(r[0], []).append(r)
    if items is None:
        items = [(split, it) for split in splits
                 for name in datasets or active_datasets()
                 for it in load_split(name, split, data_dir)]
    return [_Label(split, it, r[1], r[2] or "", int(r[3]), float(r[4]), int(r[5]), int(r[6]))
            for split, it in items if split in splits for r in by_item.get(it.id, [])]


def _existing(rt: Runtime) -> set[tuple[str, str, str]]:
    return {(r[0], r[1], r[2]) for r in rt.db.query(
        "SELECT item_id, executor_id, verifier_id FROM verifier_labels WHERE prompt_hash=?",
        (TEMPLATE_HASH,))}


def plan_judges(rt: Runtime, jobs: list[tuple[_Label, str]]) -> Estimate:
    kinds = {v.id: v.kind for v in rt.cfg.verifiers.verifiers}
    groups: dict[tuple[str, str], list[int]] = {}
    for lab, vid in jobs:
        if kinds[vid] == "judge":
            chars = len(JUDGE_SYSTEM) + len(lab.item.question) + len(lab.text) + 60
            groups.setdefault((vid, "judge"), []).append(chars)
    plan = [PlanItem(vid, t, len(c), sum(c) / len(c)) for (vid, t), c in sorted(groups.items())]
    return estimate(rt.cfg, plan)


def collect_verifier_labels(rt: Runtime, splits: list[str], verifier_ids: list[str] | None = None,
                            approve: str | None = None, workers: int = 4,
                            dry_run: bool = False, datasets: list[str] | None = None,
                            items: list[tuple[str, Item]] | None = None,
                            allow_test: bool = False) -> tuple[Estimate, VLabelSummary]:
    if "test" in splits and not allow_test:  # D-110: fixed verifiers, final evaluation only
        raise ValueError("refusing to verifier-label the frozen test split")
    vcfg = {v.id: v for v in rt.cfg.verifiers.verifiers}
    vids = verifier_ids or list(vcfg)
    labeled = load_labeled(rt, splits, datasets, items=items)
    answers = {(lab.item.id, lab.executor_id): lab for lab in labeled}
    have = _existing(rt)
    planned: list[tuple[_Label, str]] = []  # the whole plan, finished jobs included
    jobs: list[tuple[_Label, str]] = []
    skipped = 0
    composites = [vid for vid in vids if vcfg[vid].kind == "all"]
    vids = [vid for vid in vids if vcfg[vid].kind != "all"]
    for lab in labeled:
        for vid in vids:
            v = vcfg[vid]
            if v.kind == "agreement" and v.executor == lab.executor_id:
                continue  # a model agreeing with itself is not a second opinion
            planned.append((lab, vid))
            if (lab.item.id, lab.executor_id, vid) in have:
                skipped += 1
                continue
            jobs.append((lab, vid))
    # The approval code hashes the whole plan, so a resumed run keeps the approved code
    # (D-127). Hashing only the jobs left changed the code after every partial run.
    est = plan_judges(rt, planned)
    left = plan_judges(rt, jobs)
    est.left_calls, est.left_usd = left.total_calls, left.total_usd
    summ = VLabelSummary(skipped_existing=skipped)
    if dry_run:
        return est, summ
    if left.paid:  # nothing paid left to run -> no approval needed (free verifiers only)
        check_approval(est, approve)
    summ.run_id = rt.pipeline.start_run(setup="VLABEL", meta={"verifiers": vids,
                                                             "splits": splits,
                                                             "estimate_usd": est.total_usd})
    lock = threading.Lock()
    verifiers = rt.pipeline.verifiers
    pricer = rt.pipeline.pricer
    rows: list[tuple] = []

    def one(job: tuple[_Label, str]) -> None:
        lab, vid = job
        v = vcfg[vid]
        task_type = lab.item.task_type
        try:
            if v.kind == "agreement":
                partner = answers.get((lab.item.id, v.executor))
                if partner is None:
                    return
                agree = answers_agree(task_type, lab.text, partner.text,
                                      lab.item.question)
                vr = VerifierResult(verifier_id=vid, passed=bool(agree),
                                    applicable=agree is not None, cost_usd=partner.cost,
                                    tokens_in=partner.tokens_in, tokens_out=partner.tokens_out)
            elif v.kind in LOCAL_SCOPE and task_type not in LOCAL_SCOPE[v.kind]:
                vr = VerifierResult(verifier_id=vid, passed=False, applicable=False)
            else:
                meta = {"task_type": task_type, "answer": reference_response(lab.item),
                        "difficulty": latent_difficulty(lab.item)}  # last two: mock only
                task = ExecTask(query_id=f"{lab.item.id}|{lab.executor_id}",
                                messages=build_messages(lab.item), meta=meta)
                vr = verifiers[vid].verify(task, ExecResult(executor_id=lab.executor_id,
                                                            text=lab.text))
        except Exception as e:  # one failed check must not stop the batch
            with lock:
                summ.errors += 1
                if len(summ.error_samples) < 5:
                    summ.error_samples.append(f"{vid}: {type(e).__name__}: {str(e)[:160]}")
            return
        if v.kind == "judge":
            rt.ledger.write([CostRow(
                run_id=summ.run_id, query_id=f"{lab.item.id}|{lab.executor_id}|{vid}",
                stage="VLABEL", component="verifier_labels", cost_term="verifier",
                executor_id=vid, model_name=v.model, tokens_in=vr.tokens_in,
                tokens_out=vr.tokens_out, cost_usd=vr.cost_usd, latency_ms=vr.latency_ms,
                price_version=pricer.version, prompt_hash=TEMPLATE_HASH)])
        with lock:
            rows.append((lab.item.id, lab.executor_id, vid, TEMPLATE_HASH, int(vr.applicable),
                         int(vr.passed), vr.cost_usd, vr.tokens_in, vr.tokens_out,
                         vr.latency_ms, summ.run_id, now_iso()))
            summ.done += 1
            if v.kind == "judge":
                summ.cost_usd += vr.cost_usd
            if len(rows) >= 500:
                _flush(rt, rows)

    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(one, jobs))
    with lock:
        _flush(rt, rows)
    if composites:  # free: derived from the members' stored verdicts (D-082)
        summ.done += derive_composites(rt, composites, summ.run_id)
    rt.pipeline.finish_run()
    for r in rt.db.query(
            "SELECT v.verifier_id, l.correct, AVG(v.passed) FROM verifier_labels v "
            "JOIN labels l ON l.item_id=v.item_id AND l.executor_id=v.executor_id "
            "AND l.prompt_hash=v.prompt_hash "
            "AND l.sample=0 GROUP BY v.verifier_id, l.correct"):
        summ.pass_rates.setdefault(r[0], {})["right" if r[1] else "wrong"] = float(r[2])
    return est, summ


def derive_composites(rt: Runtime, composite_ids: list[str], run_id: str | None) -> int:
    """Store `all` verdicts computed from the members' rows (no model calls). A composite
    row exists only where every member has a row (e.g. agreement never checks its own
    partner's answers)."""
    from certcascade.verifiers.composite import combine

    vcfg = {v.id: v for v in rt.cfg.verifiers.verifiers}
    have: dict[tuple[str, str], dict[str, tuple[int, int, float]]] = {}
    for r in rt.db.query("SELECT item_id, executor_id, verifier_id, applicable, passed, "
                         "cost_usd FROM verifier_labels WHERE prompt_hash=?",
                         (TEMPLATE_HASH,)):
        have.setdefault((r[0], r[1]), {})[r[2]] = (int(r[3]), int(r[4]), float(r[5]))
    rows: list[tuple] = []
    for cid in composite_ids:
        members = vcfg[cid].members
        for (item, ex), row in have.items():
            if all(m in row for m in members):
                a, p, c = combine([row[m] for m in members])
                rows.append((item, ex, cid, TEMPLATE_HASH, a, p, c, 0, 0, 0.0, run_id,
                             now_iso()))
    _flush(rt, rows)
    return len(rows)


def _flush(rt: Runtime, rows: list[tuple]) -> None:
    if rows:
        rt.db.executemany("INSERT OR REPLACE INTO verifier_labels VALUES "
                          "(?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        rows.clear()
