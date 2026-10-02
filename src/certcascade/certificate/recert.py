"""N5 recertification by replay + carry-over (docs/03 N5 mechanism 5, docs/08 §7 Lemma B).

After a change in executor e:
 1. replay the stored CALIBRATION prompts on the changed executor;
 2. Eq(old, new) per grading type, SOUND for the grader Y (Eq => same Y):
      numeric     same extracted number (the grader's own extractor)
      mc          same extracted option letter
      math_expr   same Math-Verify parse of the final answer
      code        identical extracted program (labels from tests are free anyway)
    equivalent -> the old correctness label is CARRIED (no labeling cost);
    not equivalent (the flip set) -> a new label (here: automatic grading; in production a
    paid/human label; this count is what Proposition C is about);
    flag n5.carry_over=false relabels everything (ablation);
 3. verifier verdicts are kept only for byte-identical answers, else re-run (they are not a
    function of the extracted answer);
 4. the family certificates are re-tested by re-running the SAME fixed sequence (order from
    train, data-independent of calibration) on the updated calibration labels: by Lemma B
    the statistic equals full relabeling, so the new certificate is as valid as a fresh one;
 5. new cells are issued with epoch + 1 and the current fingerprints; superseded cells stay
    revoked. The N4 length policy and the N1 pairing are kept (marked for re-audit).
Every replay call is a ledger row (stage RECERT, cost term `recert`).
"""

from __future__ import annotations

import concurrent.futures as cf
import threading
from dataclasses import dataclass, field

from certcascade.core.ids import now_iso, sha
from certcascade.core.types import CostRow, ExecResult, ExecTask
from certcascade.evalkit.datasets import Item
from certcascade.evalkit.grading import (
    extract_code,
    extract_mc,
    extract_numeric,
    grade,
    reference_response,
)
from certcascade.evalkit.mock_difficulty import latent_difficulty
from certcascade.evalkit.prompts import TEMPLATE_HASH, build_messages


def _num(text: str) -> float | None:
    n = extract_numeric(text)
    try:
        return float(n.replace(",", "").replace("$", "")) if n else None
    except ValueError:
        return None


def equivalent(item: Item, old: str, new: str) -> bool:
    """Sound equivalence for the item's grader (Eq => identical correctness label)."""
    if old == new:
        return True
    if item.grading == "numeric":
        a, b = _num(old), _num(new)
        return a is not None and b is not None and abs(a - b) < 1e-9
    if item.grading == "mc":
        a, b = extract_mc(old), extract_mc(new)
        return a is not None and a == b
    if item.grading == "math_expr":
        from certcascade.evalkit.grading import _POOL, MATH_TIMEOUT_S

        def work() -> bool:
            from math_verify import parse

            pa, pb = parse(old, parsing_timeout=None), parse(new, parsing_timeout=None)
            return bool(pa) and str(pa) == str(pb)

        try:
            return _POOL.submit(work).result(timeout=MATH_TIMEOUT_S)
        except cf.TimeoutError:
            return False
    if item.grading == "code_tests":
        norm = lambda t: "\n".join(x.rstrip() for x in extract_code(t).strip().splitlines())  # noqa: E731
        return norm(old) == norm(new)
    return False


@dataclass
class RecertReport:
    executor: str
    replayed: int = 0
    carried: int = 0
    flips: int = 0  # new labels needed
    labels_changed: int = 0  # flips whose correctness actually differs
    verdicts_rerun: int = 0
    replay_cost_usd: float = 0.0
    families: dict[str, dict] = field(default_factory=dict)
    cells_issued: int = 0
    carry_over: bool = True
    errors: int = 0

    @property
    def label_savings(self) -> float:
        return 1.0 - self.flips / self.replayed if self.replayed else 0.0


def replay_executor(rt, executor_id: str, items: list[tuple[str, Item]], run_id: str,
                    carry_over: bool = True, workers: int = 4) -> RecertReport:
    """Steps 1-3: replay, carry or relabel, update the label + verifier matrices."""
    rep = RecertReport(executor_id, carry_over=carry_over)
    ex = rt.pipeline.executors[executor_id]
    pricer = rt.pipeline.pricer
    old = {r[0]: (r[1] or "", int(r[2])) for r in rt.db.query(
        "SELECT item_id, text, correct FROM labels WHERE executor_id=? AND prompt_hash=? "
        "AND sample=0", (executor_id, TEMPLATE_HASH))}
    lock = threading.Lock()
    vids = [v.id for v in rt.cfg.verifiers.verifiers]

    def one(job: tuple[str, Item]) -> None:
        split, it = job
        if it.id not in old:
            return
        old_text, old_y = old[it.id]
        meta = {"answer": reference_response(it), "difficulty": latent_difficulty(it),
                "task_type": it.task_type}  # answer/difficulty: mock hints only
        task = ExecTask(query_id=f"{it.id}|{executor_id}", messages=build_messages(it),
                        meta=meta, max_tokens=2048)
        try:
            from certcascade.pipeline.execution import execute_with_guard

            res, rounds = execute_with_guard(ex, task)
        except Exception:  # noqa: BLE001 - counted, the item keeps its revoked state
            with lock:
                rep.errors += 1
            return
        cost = sum(pricer.cost(executor_id, r.tokens_in, r.tokens_out, r.cached_tokens)
                   for r in rounds)
        eq = carry_over and equivalent(it, old_text, res.text)
        if eq:
            y, extracted = old_y, None
        else:
            ok, extracted = grade(it, res.text)
            y = int(ok)
        rt.ledger.write([CostRow(run_id=run_id, query_id=task.query_id, stage="RECERT",
                                 component="replay", cost_term="recert",
                                 executor_id=executor_id, model_fingerprint=res.model_fingerprint,
                                 tokens_in=res.tokens_in, tokens_out=res.tokens_out,
                                 cost_usd=cost, price_version=pricer.version,
                                 prompt_hash=TEMPLATE_HASH, extra={"carried": eq})])
        rt.db.execute("INSERT INTO replays (event_id, item_id, old_answer_hash, "
                      "new_answer_hash, equivalent, carried_label) VALUES (?,?,?,?,?,?)",
                      (None, it.id, sha(old_text, 16), sha(res.text, 16), int(eq),
                       old_y if eq else None))
        rt.db.execute(
            "UPDATE labels SET text=?, correct=?, model_fingerprint=?, tokens_in=?, "
            "tokens_out=?, cost_usd=?, ts=?, extracted=COALESCE(?, extracted) WHERE item_id=? "
            "AND executor_id=? AND prompt_hash=? AND sample=0",
            (res.text if rt.cfg.settings.log_content else "", y, res.model_fingerprint,
             res.tokens_in, res.tokens_out, cost, now_iso(), extracted, it.id, executor_id,
             TEMPLATE_HASH))
        rerun = 0
        if res.text != old_text:
            # verifier verdicts are not functions of the extracted answer: re-run them
            for vid in vids:
                vcfg = next(v for v in rt.cfg.verifiers.verifiers if v.id == vid)
                if vcfg.kind == "agreement":
                    continue  # recomputed from the matrix by the next verify-labels run
                vr = rt.pipeline.verifiers[vid].verify(
                    task, ExecResult(executor_id=executor_id, text=res.text))
                rt.db.execute("INSERT OR REPLACE INTO verifier_labels VALUES "
                              "(?,?,?,?,?,?,?,?,?,?,?,?)",
                              (it.id, executor_id, vid, TEMPLATE_HASH, int(vr.applicable),
                               int(vr.passed), vr.cost_usd, vr.tokens_in, vr.tokens_out,
                               vr.latency_ms, run_id, now_iso()))
                rerun += 1
        with lock:
            rep.replayed += 1
            rep.carried += int(eq)
            rep.flips += int(not eq)
            rep.labels_changed += int(y != old_y)
            rep.replay_cost_usd += cost
            rep.verdicts_rerun += rerun

    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(one, items))
    return rep


def recertify(rt, executor_id: str, workers: int = 4) -> RecertReport:
    """Replay + carry-over for one changed executor, then re-test every family on the same
    fixed sequence and reissue cells (new epoch). Uses the existing estimator and pairing."""
    from pathlib import Path

    from certcascade.calibration.cells import build_cells
    from certcascade.calibration.fit import calibrate
    from certcascade.calibration.n1 import attach_verdicts
    from certcascade.certificate.changes import component_fingerprints
    from certcascade.certificate.fingerprint import FingerprintStore, probe
    from certcascade.estimator import DifficultyEstimator
    from certcascade.estimator.features import Featurizer
    from certcascade.evalkit.calibrate_run import to_points
    from certcascade.evalkit.datasets import load_split
    from certcascade.evalkit.matrix import (
        TASK_OF_DATASET,
        executor_order,
        load_matrix,
        load_verifier_matrix,
    )
    from certcascade.evalkit.verifier_labels import collect_verifier_labels
    from certcascade.router.policy import CalibratedPolicy

    cfg = rt.cfg
    art = Path(cfg.settings.artifacts_dir)
    old_policy = CalibratedPolicy.load(art / "policy.json")
    ev = rt.db.query("SELECT id FROM change_events WHERE component=? ORDER BY id DESC LIMIT 1",
                     (executor_id,))
    run_id = rt.pipeline.start_run(setup="RECERT", meta={"executor": executor_id,
                                                         "change_event": ev[0][0] if ev else None})
    items = [("calibration", it) for name in sorted(TASK_OF_DATASET)
             for it in load_split(name, "calibration")]
    rep = replay_executor(rt, executor_id, items, run_id,
                          carry_over=rt.pipeline.flags.on("n5.carry_over"), workers=workers)
    if ev:
        rt.db.execute("UPDATE replays SET event_id=? WHERE event_id IS NULL", (ev[0][0],))
    # Agreement verdicts that used this executor's answers (as generator or partner) are stale.
    agree = [v for v in cfg.verifiers.verifiers if v.kind == "agreement"]
    if agree:
        ids = [v.id for v in agree]
        cal_ids = [(it.id,) for _, it in items]
        for v in agree:
            if v.executor == executor_id:  # this executor is the partner: rows stale
                rt.db.executemany("DELETE FROM verifier_labels WHERE verifier_id='"
                                  + v.id.replace("'", "") + "' AND item_id=?", cal_ids)
            else:  # this executor is the generator being checked
                rt.db.executemany("DELETE FROM verifier_labels WHERE verifier_id='"
                                  + v.id.replace("'", "") + "' AND executor_id='"
                                  + executor_id.replace("'", "") + "' AND item_id=?", cal_ids)
        collect_verifier_labels(rt, ["calibration"], ids, items=items)
    # Re-test the same fixed sequence on the updated calibration labels.
    feat = Featurizer(art / "embeddings_cache.npz")
    est = DifficultyEstimator.load(art / "estimator.joblib", feat)
    ex = executor_order(cfg)
    vm = load_verifier_matrix(rt.db)
    tr_pts = to_points(est, load_matrix(rt.db, ["train"], ex))
    cal_pts = to_points(est, load_matrix(rt.db, ["calibration"], ex))
    for pts in (tr_pts, cal_pts):
        attach_verdicts(pts, vm)
    feat.save()
    m = old_policy.meta
    new = calibrate(tr_pts, cal_pts, ex, m["epsilon"], m["delta"], m["guarantee"], m["margin"],
                    100, old_policy.estimator_version, m.get("pairings") or {},
                    m.get("max_escalations", cfg.policy.max_escalations))
    new.length = old_policy.length
    for k in ("length_note", "session", "breakeven"):
        new.meta[k] = m.get(k)
    new.meta["recertified"] = {"executor": executor_id, "run_id": run_id, "flips": rep.flips,
                               "replayed": rep.replayed,
                               "stale": ["n4.length", "n1.pairing", "n2.session",
                                         "breakeven"]}
    new.save(art / "policy.json")
    rt.pipeline._d_cache = None
    fps = component_fingerprints(rt.pipeline, False, None)
    store = FingerprintStore(rt.db)
    for e in ex:  # behavior: re-probe the changed executor if it was ever probed
        if store.latest(e, "probe"):
            if e == executor_id:
                fps[e] = probe(rt.pipeline.executors[e])[0]
                store.record(e, fps[e], "probe")
            else:
                fps[e] = store.latest(e, "probe")
    fps["policy"] = new.version
    epoch = 1 + max([c.epoch for c in rt.pipeline.registry.list_cells()] or [0])
    cells = build_cells(new, cal_pts, fps)
    for c in cells:
        c.epoch = epoch
        rt.pipeline.registry.reissue(c, f"recertified after change in {executor_id}")
    rt.pipeline.registry.retire_except({c.key.cell_id for c in cells},
                                       f"superseded by recertified policy {new.version}")
    rep.cells_issued = sum(c.state == "CERTIFIED" for c in cells)
    for fam, tp in new.tasks.items():
        if tp.pooled_into:
            continue
        old_tp = old_policy.tasks.get(fam)
        rep.families[fam] = {"certified": tp.certified, "n": tp.n, "k": tp.k,
                             "p_value": tp.p_value, "cuts": tp.cuts, "verify": tp.verify,
                             "old_cuts": old_tp.cuts if old_tp else None}
    rt.pipeline.finish_run()
    return rep
