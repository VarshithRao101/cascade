"""`cascade` command line (docs/10 §6). P0 commands: init, serve, ask, eval, report, doctor."""

from __future__ import annotations

import json
import platform
import sys

import typer

from certcascade import __version__
from certcascade.config.loader import init_config, load_config
from certcascade.core.errors import CascadeError
from certcascade.core.ids import new_id
from certcascade.core.types import Message, TaskRequest

app = typer.Typer(add_completion=False, help="CASCADE: self-healing, risk-certified LLM routing")

# Windows consoles default to cp1252; never crash on a non-ASCII character in output.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(errors="replace")


@app.command()
def init(config_dir: str = "config", overwrite: bool = False) -> None:
    """Write config templates into ./config (never overwrites unless asked)."""
    written = init_config(config_dir, overwrite=overwrite)
    typer.echo(f"wrote {len(written)} file(s) to {config_dir}/" if written else "config exists")


@app.command()
def ask(question: str, config_dir: str | None = None, detailed: bool = False,
        as_json: bool = typer.Option(False, "--json")) -> None:
    """Ask one question through the pipeline."""
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        req = TaskRequest(query_id=new_id("q"), source="cli",
                          messages=[Message(role="user", content=question)])
        req.overrides.detailed = detailed
        try:
            resp = rt.pipeline.handle(req)
        except CascadeError as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(3) from None
    finally:
        rt.close()
    if as_json:
        typer.echo(resp.model_dump_json(indent=2))
    else:
        typer.echo(resp.text)
        typer.echo(f"[{resp.tier}/{resp.executor_id} | {resp.assurance} | "
                   f"${resp.cost_usd:.6f} | {resp.latency_ms:.0f} ms]", err=True)


@app.command(name="eval")
def eval_(suite: str = "smoke", config_dir: str | None = None) -> None:
    """Run an evaluation suite (P0: smoke)."""
    from certcascade.runtime import build_runtime

    if suite != "smoke":
        raise typer.BadParameter("P0 provides only --suite smoke")
    from certcascade.evalkit.smoke import run_smoke

    rt = build_runtime(config_dir)
    try:
        s = run_smoke(rt)
    finally:
        rt.close()
    typer.echo(s["text"])
    typer.echo(f"report: {s['report_path']}")


@app.command()
def data(action: str = typer.Argument("pull", help="pull | status")) -> None:
    """Pull benchmark datasets and freeze splits (data/SPLITS.lock)."""
    from certcascade.evalkit.datasets import DATASETS, freeze_splits, pull

    for name in DATASETS:
        if action == "pull":
            pull(name)
        e = freeze_splits(name)
        typer.echo(f"{name:<14} n={e['n']:<5} {e['sizes']}  license: {e['license']}")


def _ignore_ctrl_c() -> None:
    """Unattended batch jobs were being killed by stray console Ctrl+C events of unknown origin
    (stderr showed only "^C"). Log each one with a timestamp and keep running."""
    import signal
    from datetime import datetime

    def _log(signum, frame) -> None:  # noqa: ARG001
        print(f"[cascade] ignored Ctrl+C at {datetime.now().isoformat(timespec='seconds')}",
              file=sys.stderr, flush=True)

    signal.signal(signal.SIGINT, _log)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _log)


@app.command()
def labels(
    datasets: str = "gsm8k,math500,mmlu_pro,humanevalplus,mbppplus",
    splits: str = "train,audit,calibration,validation",
    executors: str = "all",
    limit: int = typer.Option(0, help="max items per dataset+split (0 = all)"),
    workers: int = 4,
    approve: str | None = typer.Option(None, help="approval code printed by the dry run"),
    dry_run: bool = typer.Option(False, "--dry-run", help="only print the cost estimate"),
    config_dir: str | None = None,
    detached: bool = typer.Option(False, "--detached",
                                  help="unattended: log and ignore Ctrl+C (stop by killing it)"),
    final_test: bool = typer.Option(False, "--final-test",
                                    help="allow the FROZEN test split (final evaluation only; "
                                         "owner-approved, D-108)"),
) -> None:
    """Collect graded answers of every executor (the label matrix). Paid plans need --approve."""
    from certcascade.evalkit.datasets import load_split
    from certcascade.executors.api_llm import set_key_wait, set_request_deadline

    if detached:
        _ignore_ctrl_c()
    set_key_wait(2 * 3600)  # batch job: pause while every key rests, instead of stopping
    set_request_deadline(None)  # batch job: patience over latency (D-100)
    from certcascade.evalkit.estimate import ApprovalRequired
    from certcascade.evalkit.labels import collect_labels, plan_for
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        ex_ids = (list(rt.pipeline.executors) if executors == "all"
                  else [e.strip() for e in executors.split(",")])
        items = []
        for ds_name in datasets.split(","):
            for sp in splits.split(","):
                its = load_split(ds_name.strip(), sp.strip())
                items += [(sp.strip(), it) for it in (its[:limit] if limit else its)]
        est = plan_for(rt, items, ex_ids)
        typer.echo(est.table())
        if dry_run:
            return
        try:
            s = collect_labels(rt, items, ex_ids, approve=approve, workers=workers,
                               allow_test=final_test)
        except ApprovalRequired as e:
            typer.echo(str(e).splitlines()[0], err=True)
            raise typer.Exit(2) from None
        typer.echo(f"run {s.run_id}: done={s.done} skipped={s.skipped_existing} "
                   f"errors={s.errors} cost=${s.cost_usd:.4f}")
        if s.quota_exhausted:
            typer.echo(f"STOPPED: QUOTA EXHAUSTED on key {s.quota_exhausted}; {s.not_started} "
                       "jobs not started. Put a new key in .env / keyring, point api_key_env at "
                       "it, and re-run the same command (finished labels are kept).", err=True)
        elif s.circuit_open:
            typer.echo(f"STOPPED: CIRCUIT OPEN after repeated provider failures; "
                       f"{s.not_started} jobs not started. Re-run later (resumable).", err=True)
        for ex, accs in s.accuracy.items():
            typer.echo(f"  {ex:<16} " + "  ".join(f"{d}={a:.1%}" for d, a in accs.items()))
        for msg in s.error_samples:
            typer.echo(f"  error: {msg}", err=True)
    finally:
        rt.close()


@app.command(name="labels-regrade")
def labels_regrade(apply: bool = typer.Option(True, "--apply/--dry-run"),
                   config_dir: str | None = None) -> None:
    """Re-grade stored answers with the current graders (free: no model calls). Use after a
    grader fix; prints every changed label count per executor and dataset."""
    from collections import Counter

    from certcascade.evalkit.datasets import load_items
    from certcascade.evalkit.grading import grade
    from certcascade.evalkit.matrix import active_datasets
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        items = {it.id: it for name in active_datasets() for it in load_items(name)}
        rows = rt.db.query("SELECT item_id, executor_id, prompt_hash, sample, text, correct "
                           "FROM labels WHERE text IS NOT NULL AND text != ''")
        changed: Counter = Counter()
        updates = []
        for item_id, ex, ph, sample, text, old in rows:
            it = items.get(item_id)
            if it is None or it.grading == "code_tests":
                continue  # code labels come from test runs, not text extraction
            ok, extracted = grade(it, text)
            if int(ok) != int(old):
                changed[(ex, it.dataset, f"{old}->{int(ok)}")] += 1
                updates.append((int(ok), extracted, item_id, ex, ph, sample))
        if apply and updates:
            rt.db.executemany("UPDATE labels SET correct=?, extracted=? WHERE item_id=? AND "
                              "executor_id=? AND prompt_hash=? AND sample=?", updates)
    finally:
        rt.close()
    typer.echo(f"{len(rows)} stored answers re-graded; {len(updates)} labels changed"
               + ("" if apply else " (dry run: nothing written)"))
    for (ex, ds, ch), n in sorted(changed.items()):
        typer.echo(f"  {ex:<12} {ds:<10} {ch}: {n}")


@app.command(name="labels-length")
def labels_length(
    datasets: str = "gsm8k,math500,mmlu_pro,humanevalplus,mbppplus",
    splits: str = "train,calibration,validation",
    executors: str = "all",
    limit: int = typer.Option(0, help="max items per dataset+split (0 = all)"),
    workers: int = 4,
    approve: str | None = typer.Option(None, help="approval code for paid plans"),
    config_dir: str | None = None,
) -> None:
    """N4 length labels: every executor at every length class L0..L3."""
    from certcascade.evalkit.datasets import load_split
    from certcascade.evalkit.estimate import ApprovalRequired
    from certcascade.evalkit.length_labels import collect_length_labels
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        ex_ids = (list(rt.pipeline.executors) if executors == "all"
                  else [e.strip() for e in executors.split(",")])
        items = []
        for ds_name in datasets.split(","):
            for sp in splits.split(","):
                its = load_split(ds_name.strip(), sp.strip())
                items += [(sp.strip(), it) for it in (its[:limit] if limit else its)]
        try:
            s = collect_length_labels(rt, items, ex_ids, approve=approve, workers=workers)
        except ApprovalRequired as e:
            typer.echo(str(e), err=True)
            raise typer.Exit(2) from None
        typer.echo(f"run {s.run_id}: done={s.done} skipped={s.skipped} errors={s.errors} "
                   f"cost=${s.cost_usd:.4f}")
        for c in s.accuracy:
            typer.echo(f"  {c}: accuracy {s.accuracy[c]:.1%}, mean output tokens "
                       f"{s.tokens_out[c]:.0f}")
    finally:
        rt.close()


@app.command(name="labels-sessions")
def labels_sessions(
    executors: str = "all",
    sessions: int = typer.Option(150, help="CoQA sessions from the frozen 'measure' split"),
    turns: int = typer.Option(6, help="turns per session (first T questions)"),
    workers: int = 4,
    approve: str | None = typer.Option(None, help="approval code printed by the dry run"),
    dry_run: bool = typer.Option(False, "--dry-run", help="only print the cost estimate"),
    config_dir: str | None = None,
) -> None:
    """N2 multi-turn labels on CoQA: own-history runs + one handoff per executor pair (D-126)."""
    from pathlib import Path

    from certcascade.evalkit.estimate import ApprovalRequired
    from certcascade.evalkit.sessions import (
        RAW,
        collect_session_labels,
        load_sessions,
        plan_for,
        pull_coqa,
        sample_sessions,
    )
    from certcascade.runtime import build_runtime

    if not (Path("data") / RAW).exists():
        typer.echo(f"pulled {pull_coqa()}")
    rt = build_runtime(config_dir)
    try:
        ex_ids = (list(rt.pipeline.executors) if executors == "all"
                  else [e.strip() for e in executors.split(",")])
        ss = sample_sessions(load_sessions("measure"), sessions, turns)
        typer.echo(plan_for(rt, ss, ex_ids, turns).table())
        if dry_run:
            return
        try:
            s = collect_session_labels(rt, ss, ex_ids, turns, approve, workers)
        except ApprovalRequired as e:
            typer.echo(str(e).splitlines()[0], err=True)
            raise typer.Exit(2) from None
        typer.echo(f"run {s.run_id}: done={s.done} skipped={s.skipped} errors={s.errors} "
                   f"cost=${s.cost_usd:.4f}")
        if s.quota_exhausted:
            typer.echo(f"STOPPED: QUOTA EXHAUSTED on key {s.quota_exhausted}; re-run later "
                       "(finished turns are kept).", err=True)
        for msg in s.error_samples:
            typer.echo(f"  error: {msg}", err=True)
    finally:
        rt.close()


@app.command(name="switch-matrix")
def switch_matrix_cmd(
    executors: str = "all",
    sessions: int = 150,
    turns: int = 6,
    config_dir: str | None = None,
) -> None:
    """N2: measured handoff drift per executor pair from `labels-sessions` (free, no calls)."""
    from datetime import UTC, datetime
    from pathlib import Path

    from certcascade.evalkit.sessions import (
        format_matrix,
        load_sessions,
        sample_sessions,
        switch_matrix,
    )
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        ex_ids = (list(rt.pipeline.executors) if executors == "all"
                  else [e.strip() for e in executors.split(",")])
        ss = sample_sessions(load_sessions("measure"), sessions, turns)
        text = format_matrix(switch_matrix(rt, ex_ids, ss, turns),
                             datetime.now(UTC).strftime("%Y-%m-%d"))
        out = Path(rt.cfg.settings.runs_dir) / "switch_matrix.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    finally:
        rt.close()
    typer.echo(text)
    typer.echo(f"saved: {out}")


@app.command(name="verify-labels")
def verify_labels(
    splits: str = "train,audit,calibration,validation",
    verifiers: str = "all",
    datasets: str = "all",
    workers: int = 4,
    approve: str | None = typer.Option(None, help="approval code printed by the dry run"),
    dry_run: bool = typer.Option(False, "--dry-run", help="only print the cost estimate"),
    config_dir: str | None = None,
    final_test: bool = typer.Option(False, "--final-test",
                                    help="allow the FROZEN test split (fixed verifiers, final "
                                         "evaluation only; D-110)"),
) -> None:
    """Run every verifier on every labeled answer (N1). Judge calls are paid: --approve."""
    from certcascade.evalkit.estimate import ApprovalRequired
    from certcascade.evalkit.verifier_labels import collect_verifier_labels
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        vids = None if verifiers == "all" else [v.strip() for v in verifiers.split(",")]
        ds = None if datasets == "all" else [d.strip() for d in datasets.split(",")]
        sp = [x.strip() for x in splits.split(",")]
        est, _ = collect_verifier_labels(rt, sp, vids, dry_run=True, datasets=ds,
                                         allow_test=final_test)
        typer.echo(est.table() if est.items else "no paid verifier calls in this plan")
        if dry_run:
            return
        try:
            _, s = collect_verifier_labels(rt, sp, vids, approve, workers, datasets=ds,
                                           allow_test=final_test)
        except ApprovalRequired as e:
            typer.echo(str(e).splitlines()[0], err=True)
            raise typer.Exit(2) from None
        typer.echo(f"run {s.run_id}: done={s.done} skipped={s.skipped_existing} "
                   f"errors={s.errors} judge cost=${s.cost_usd:.4f}")
        for v, r in sorted(s.pass_rates.items()):
            typer.echo(f"  {v:<14} pass|wrong={r.get('wrong', 0):.1%}  "
                       f"pass|right={r.get('right', 0):.1%}")
        for msg in s.error_samples:
            typer.echo(f"  error: {msg}", err=True)
    finally:
        rt.close()


@app.command(name="audit-verifiers")
def audit_verifiers(band: str = typer.Option("all", help="all | bands"),
                    config_dir: str | None = None) -> None:
    """Show the blind-spot audit (β, φ per family/executor/verifier/band) from the last
    `cascade calibrate` (audit split)."""
    from certcascade.calibration.audits import AUDIT_ALPHA
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        rows = rt.db.query(
            "SELECT task_type, executor_id, verifier_id, band, n_wrong, n_wrong_passed, "
            "n_right, n_right_failed, beta, beta_ucb, phi, ts FROM verifier_audits "
            "ORDER BY task_type, verifier_id, executor_id, band")
    finally:
        rt.close()
    if not rows:
        typer.echo("no audits yet: run `cascade verify-labels`, then `cascade calibrate`")
        raise typer.Exit(1)
    typer.echo(f"Verifier audits (audit split; UCB at {1 - AUDIT_ALPHA:.0%}; ts {rows[0][11]})")
    typer.echo("| family | verifier | executor | band | wrong | beta | beta UCB | right | phi |")
    typer.echo("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        if (band == "all") != (r[3] == "all"):
            continue
        typer.echo(f"| {r[0]} | {r[2]} | {r[1]} | {r[3]} | {r[4]} | {r[8]:.2f} | "
                   f"{r[9]:.2f} | {r[6]} | {r[10]:.2f} |")


@app.command()
def baselines(split: str = "validation", tune_split: str = "calibration",
              routellm: bool = True, config_dir: str | None = None) -> None:
    """Baselines A / A0 / B from the label matrix, with bootstrap CIs."""
    from certcascade.config.loader import load_config as _lc
    from certcascade.core.ids import run_id as _rid
    from certcascade.evalkit.baselines import run_baselines
    from certcascade.storage.db import Database

    cfg = _lc(config_dir)
    db = Database(cfg.settings.db_path)
    try:
        out_dir = f"{cfg.settings.runs_dir}/{_rid()}_baselines"
        out = run_baselines(db, cfg, report_split=split, tune_split=tune_split,
                            use_routellm=routellm, out_dir=out_dir)
        typer.echo(out["table"])
        typer.echo(f"saved: {out_dir}/baselines.md")
    finally:
        db.close()


@app.command()
def calibrate(epsilon: float | None = None, delta: float | None = None,
              guarantee: str | None = typer.Option(None, help="G-rel | G-abs"),
              margin: bool = True, config_dir: str | None = None) -> None:
    """Train the estimator, certify routing boundaries, write cells to the registry."""
    from certcascade.evalkit.calibrate_run import run_calibration
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        r = run_calibration(rt, epsilon, delta, guarantee, margin)
    finally:
        rt.close()
    p = r.policy
    typer.echo(f"estimator {p.estimator_version} trained on {r.n_train}; calibrated on "
               f"{r.n_cal}; policy {p.version}; {r.cells_written} cells; {r.seconds:.0f}s")
    typer.echo(f"guarantee {p.meta['guarantee']}: excess error <= {p.meta['epsilon']} "
               f"with prob >= 1-{p.meta['delta']} "
               f"(per family delta {p.meta['delta_per_family']:.4f})")
    typer.echo(f"verifiers (N1): audit split n={r.n_audit}, {r.audit_cells} audit cells; "
               f"pairings {p.meta.get('pairings') or 'none (no verifier labels)'}")
    typer.echo(f"length (N4): {p.meta.get('length_note', '-')}")
    sm = p.meta.get("session")
    typer.echo("sessions (N2): " + ("not calibrated (no measured handoff drift)" if not sm else
               f"alpha={sm['alpha']} gamma={sm['gamma_up']}/{sm['gamma_down']} "
               f"pinned={sm['pinned']} fallback={sm['fallback_strongest']} n={sm['n']} "
               f"mean loss={sm['mean_loss']:.3f} p={sm['p_value']:.4f} "
               f"{'CERTIFIED' if sm['certified'] else 'not certified'} ({sm['note']})"))
    for fam, lp in sorted(p.length.items()):
        typer.echo(f"  {fam:<9} offset={lp['offset']:+d} n={lp['n']} k={lp['k']} "
                   f"p={lp['p_value']:.4f} {'CERTIFIED' if lp['certified'] else 'not certified'}"
                   f"  eps_len={lp['epsilon']}")
    for t, tp in sorted(p.tasks.items()):
        tag = "CERTIFIED" if tp.certified else "not certified"
        mode = "verify+escalate" if tp.verify else "route-only"
        typer.echo(f"  {t:<9} cuts={tp.cuts} {mode} n={tp.n} k={tp.k} p={tp.p_value:.4f} {tag}"
                   f"{' (pooled)' if tp.pooled_into else ''}  {tp.note}")


@app.command(name="evaluate-d")
def evaluate_d(resplits: int = 20, config_dir: str | None = None) -> None:
    """Replay Setup D-lite vs A/A0 on validation + guarantee-validity re-splits."""
    from pathlib import Path

    from certcascade.estimator import DifficultyEstimator
    from certcascade.estimator.features import Featurizer
    from certcascade.evalkit.dlite_eval import format_report, replay_validation, validity_resplits
    from certcascade.router.policy import CalibratedPolicy
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        art = Path(rt.cfg.settings.artifacts_dir)
        feat = Featurizer(art / "embeddings_cache.npz")
        est = DifficultyEstimator.load(art / "estimator.joblib", feat)
        pol = CalibratedPolicy.load(art / "policy.json")
        rows = replay_validation(rt, pol, est)
        vr = validity_resplits(rt, est, pol.meta["epsilon"], pol.meta["delta"], resplits,
                               guarantee=pol.meta["guarantee"], margin=pol.meta["margin"])
        feat.save()
        text = format_report(rows, vr)
        out = Path(rt.cfg.settings.runs_dir) / "dlite_report.md"
        out.write_text(text + "\n", encoding="utf-8")
        typer.echo(text)
        typer.echo(f"saved: {out}")
    finally:
        rt.close()


@app.command(name="evaluate-n1")
def evaluate_n1_cmd(resplits: int = 20, config_dir: str | None = None,
                    final_test: bool = typer.Option(False, "--final-test",
                                                    help="evaluate on the FROZEN test split "
                                                         "(final, once; D-108)")) -> None:
    """X-N1: naive verifier cascade vs global-beta (composed) vs N1 (end to end)."""
    from pathlib import Path

    from certcascade.estimator import DifficultyEstimator
    from certcascade.estimator.features import Featurizer
    from certcascade.evalkit.n1_eval import evaluate_n1, format_n1
    from certcascade.router.policy import CalibratedPolicy
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        art = Path(rt.cfg.settings.artifacts_dir)
        feat = Featurizer(art / "embeddings_cache.npz")
        est = DifficultyEstimator.load(art / "estimator.joblib", feat)
        pol = CalibratedPolicy.load(art / "policy.json")
        split = "test" if final_test else "validation"
        rep = evaluate_n1(rt, est, pol, 0 if final_test else resplits, eval_split=split)
        rep.split = split
        feat.save()
        text = format_n1(rep)
        out = Path(rt.cfg.settings.runs_dir) / ("n1_test_report.md" if final_test
                                                else "n1_report.md")
        out.write_text(text + "\n", encoding="utf-8")
        typer.echo(text)
        typer.echo(f"saved: {out}")
    finally:
        rt.close()


@app.command(name="tiebreak-labels")
def tiebreak_labels_cmd(splits: str = "train,audit,calibration,validation",
                        collect: bool = typer.Option(True, help="run the local voter if needed"),
                        import_db: str | None = typer.Option(None, help="D-089 pilot DB"),
                        limit: int = typer.Option(0, help="max new local answers (0 = all)"),
                        config_dir: str | None = None) -> None:
    """Record local tie-break votes where the two cheap answers disagree (D-089; free)."""
    from certcascade.evalkit.tiebreak_labels import collect_tiebreak_labels
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        try:
            s = collect_tiebreak_labels(rt, splits.split(","), collect, import_db, limit)
        except RuntimeError as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(2) from None
    finally:
        rt.close()
    typer.echo(f"pair {s.pair[0]}/{s.pair[1]}: {s.disagree} disagreements; already stored "
               f"{s.stored}, imported {s.imported}, collected {s.collected}, missing {s.missing}; "
               f"votes {s.choices}")


@app.command(name="n5-real")
def n5_real_cmd(swaps: str = "t1a<-t1b,t2a<-t1b,t1b<-t1a,t2a<-t1a",
                probes_db: str | None = typer.Option(
                    None, help="database holding real probe runs (default: this world's)"),
                config_dir: str | None = None,
                recall: bool = typer.Option(False, "--recall",
                                            help="also run the D-106 recall experiment")) -> None:
    """N5 on REAL model outputs: silent swaps replayed from the label matrix (free)."""
    from pathlib import Path

    from certcascade.calibration.n1 import attach_verdicts
    from certcascade.certificate.fingerprint import select_canaries
    from certcascade.estimator import DifficultyEstimator
    from certcascade.estimator.features import Featurizer
    from certcascade.evalkit.calibrate_run import to_points
    from certcascade.evalkit.matrix import executor_order, load_matrix, load_verifier_matrix
    from certcascade.evalkit.n5_real import format_swaps, load_probe_runs, run_swap
    from certcascade.evalkit.prompts import TEMPLATE_HASH
    from certcascade.router.policy import CalibratedPolicy
    from certcascade.runtime import build_runtime
    from certcascade.storage.db import Database

    rt = build_runtime(config_dir)
    try:
        art = Path(rt.cfg.settings.artifacts_dir)
        feat = Featurizer(art / "embeddings_cache.npz")
        est = DifficultyEstimator.load(art / "estimator.joblib", feat)
        pol = CalibratedPolicy.load(art / "policy.json")
        ex = executor_order(rt.cfg)
        vm = load_verifier_matrix(rt.db)
        mats = {sp: load_matrix(rt.db, [sp], ex) for sp in ("train", "calibration", "validation")}
        items = {x.item.id: x.item for xs in mats.values() for x in xs}
        pts = {sp: to_points(est, xs) for sp, xs in mats.items()}
        for p in pts.values():
            attach_verdicts(p, vm)
        feat.save()
        texts = {(r[0], r[1]): r[2] for r in rt.db.query(
            "SELECT item_id, executor_id, text FROM labels WHERE prompt_hash=? AND sample=0",
            (TEMPLATE_HASH,))}
        runs = load_probe_runs(Database(probes_db) if probes_db else rt.db)
        # Data-driven canaries (D-083): audit items where the executors disagree most.
        extracted = {(r[0], r[1]): (r[2] or "").strip().lower() for r in rt.db.query(
            "SELECT item_id, executor_id, extracted FROM labels WHERE prompt_hash=? AND "
            "sample=0 AND split='audit' AND dataset NOT IN ('humanevalplus','mbppplus')",
            (TEMPLATE_HASH,))}
        by_item: dict[str, dict[str, str]] = {}
        for (iid, e), a in extracted.items():
            by_item.setdefault(iid, {})[e] = a
        canaries = select_canaries(by_item)
        typer.echo(f"data canaries: {len(canaries)} audit items with disagreeing answers")
        rows = []
        for pair in swaps.split(","):
            old, new = (x.strip() for x in pair.split("<-"))
            rows.append(run_swap(pol, pts["train"], pts["calibration"], pts["validation"], ex,
                                 texts, items, runs, old, new, extracted, canaries))
        text = format_swaps(rows, pol.meta["epsilon"])
        if recall:  # D-106: answer certificates, retroactive recall, dependency DAG
            from certcascade.evalkit.n5_real import recall_stream

            text += ("\n\nRetroactive recall (D-106) on REAL answers: 3,000-query stream, swap "
                     "at query 1,000, probes every 200 (first probe after the swap detects it), "
                     "30% of queries depend on a recent answer\n\n| Swap | delivered in window "
                     "| wrong in window | revoked (DAG children) | wrong caught | false recalls "
                     "| wrong left after re-answer | naive revoke-all | recall $ |\n"
                     "|---|---|---|---|---|---|---|---|---|")
            for pair in swaps.split(","):
                old, new = (x.strip() for x in pair.split("<-"))
                r = recall_stream(pol, pts["validation"], old, new, ex[-1])
                text += (f"\n| {old} <- {new} | {r.delivered_window} | {r.wrong_window} | "
                         f"{r.revoked} ({r.children}) | {r.caught}/{r.wrong_window} | "
                         f"{r.false_recall} | {r.wrong_after} | {r.naive_revoked} | "
                         f"{r.recall_cost:.4f} |")
        out = Path(rt.cfg.settings.runs_dir) / "n5_real_report.md"
        out.write_text(text + "\n", encoding="utf-8")
        typer.echo(text)
        typer.echo(f"saved: {out}")
    finally:
        rt.close()


@app.command()
def pareto(config_dir: str | None = None) -> None:
    """Cost-accuracy frontier: RouteLLM-bert threshold sweep vs CASCADE N1 at several eps."""
    from pathlib import Path

    from certcascade.calibration.n1 import attach_verdicts
    from certcascade.estimator import DifficultyEstimator
    from certcascade.estimator.features import Featurizer
    from certcascade.evalkit.calibrate_run import to_points
    from certcascade.evalkit.datasets import load_items
    from certcascade.evalkit.matrix import executor_order, load_matrix, load_verifier_matrix
    from certcascade.evalkit.pareto import cascade_curve, format_pareto, routellm_curve
    from certcascade.evalkit.routellm_b import score_items
    from certcascade.router.policy import CalibratedPolicy
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        art = Path(rt.cfg.settings.artifacts_dir)
        feat = Featurizer(art / "embeddings_cache.npz")
        est = DifficultyEstimator.load(art / "estimator.joblib", feat)
        pol = CalibratedPolicy.load(art / "policy.json")
        ex = executor_order(rt.cfg)
        vm = load_verifier_matrix(rt.db)
        pts = {}
        for sp in ("train", "calibration", "validation", "audit"):
            pts[sp] = to_points(est, load_matrix(rt.db, [sp], ex))
            attach_verdicts(pts[sp], vm)
        feat.save()
        price = {e: rt.cfg.prices.models[e].output_per_mtok for e in ex}
        weak, strong = min(price, key=price.get), ex[-1]
        names = sorted({it.dataset for it in (x.item for x in load_matrix(
            rt.db, ["validation"], ex))})
        scores = {k: v["score"] for k, v in score_items(
            [it for n in names for it in load_items(n)]).items()}
        router = routellm_curve(pts["validation"], scores, weak, strong)
        casc = cascade_curve(pts["train"], pts["calibration"], pts["validation"], pts["audit"],
                             ex, rt.cfg, pol.estimator_version, delta=pol.meta["delta"])
        text = format_pareto(router, casc, len(pts["validation"]))
        out = Path(rt.cfg.settings.runs_dir) / "pareto_report.md"
        out.write_text(text + "\n", encoding="utf-8")
        typer.echo(text)
        typer.echo(f"saved: {out}")
    finally:
        rt.close()


@app.command(name="simulate-n1")
def simulate_n1_cmd(seeds: int = 20, rhos: str = "0,0.5,1", out: str = "runs/n1_sim_report.md",
                    ) -> None:
    """SYNTHETIC check: composed global-beta vs end-to-end N1 as miss/error correlation grows."""
    from pathlib import Path

    from certcascade.evalkit.n1_sim import format_sim, run_sim

    text = format_sim(run_sim(tuple(float(r) for r in rhos.split(",")), seeds))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(text + "\n", encoding="utf-8")
    typer.echo(text)
    typer.echo(f"saved: {out}")


@app.command(name="evaluate-n2")
def evaluate_n2_cmd(resplits: int = 20, config_dir: str | None = None) -> None:
    """X-N2: strong-only vs pinned vs threshold-only vs N2 hysteresis on sessions."""
    from pathlib import Path

    from certcascade.calibration.n1 import attach_verdicts
    from certcascade.estimator import DifficultyEstimator
    from certcascade.estimator.features import Featurizer
    from certcascade.evalkit.calibrate_run import to_points
    from certcascade.evalkit.matrix import executor_order, load_matrix, load_verifier_matrix
    from certcascade.evalkit.n2_eval import evaluate_n2, format_n2, history_tokens
    from certcascade.router.policy import CalibratedPolicy
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        art = Path(rt.cfg.settings.artifacts_dir)
        feat = Featurizer(art / "embeddings_cache.npz")
        est = DifficultyEstimator.load(art / "estimator.joblib", feat)
        pol = CalibratedPolicy.load(art / "policy.json")
        ex = executor_order(rt.cfg)
        items = {sp: load_matrix(rt.db, [sp], ex) for sp in ("train", "calibration",
                                                              "validation")}
        pts = {sp: to_points(est, it) for sp, it in items.items()}
        vm = load_verifier_matrix(rt.db)
        for v in pts.values():
            attach_verdicts(v, vm)  # N1 verify-and-escalate is replayed inside each turn
        feat.save()
        try:
            rep = evaluate_n2(rt.cfg, pol, rt.pipeline.flags, pts["train"],
                              pts["calibration"], pts["validation"],
                              history_tokens(sum(items.values(), [])), ex,
                              pol.meta["epsilon"], resplits)
        except RuntimeError as e:  # e.g. no measured handoff drift yet: expected, not a crash
            typer.echo(f"N2 evaluation not possible: {e}", err=True)
            raise typer.Exit(2) from None
        text = format_n2(rep)
        out = Path(rt.cfg.settings.runs_dir) / "n2_report.md"
        out.write_text(text + "\n", encoding="utf-8")
        typer.echo(text)
        typer.echo(f"saved: {out}")
    finally:
        rt.close()


@app.command(name="evaluate-gates")
def evaluate_gates_cmd(config_dir: str | None = None) -> None:
    """Break-even gates S3a/S3b: validation replay with and without them."""
    from pathlib import Path

    from certcascade.calibration.n1 import attach_verdicts
    from certcascade.estimator import DifficultyEstimator
    from certcascade.estimator.features import Featurizer
    from certcascade.evalkit.be_eval import format_gates, replay_gates
    from certcascade.evalkit.calibrate_run import to_points
    from certcascade.evalkit.matrix import executor_order, load_matrix, load_verifier_matrix
    from certcascade.router.breakeven import BreakEven
    from certcascade.router.policy import CalibratedPolicy
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        art = Path(rt.cfg.settings.artifacts_dir)
        feat = Featurizer(art / "embeddings_cache.npz")
        est = DifficultyEstimator.load(art / "estimator.joblib", feat)
        pol = CalibratedPolicy.load(art / "policy.json")
        be = BreakEven.from_meta(pol.meta.get("breakeven"))
        if be is None:
            typer.echo("no break-even model in policy.json: run `cascade calibrate`", err=True)
            raise typer.Exit(1)
        items = load_matrix(rt.db, ["validation"], executor_order(rt.cfg))
        pts = to_points(est, items)
        attach_verdicts(pts, load_verifier_matrix(rt.db))
        feat.save()
        texts = {x.item.id: x.item.question for x in items}
        text = format_gates([replay_gates(pts, texts, pol, be, a, b)
                             for a, b in ((False, False), (True, False), (False, True),
                                          (True, True))])
        typer.echo(text)
    finally:
        rt.close()


@app.command(name="check-changes")
def check_changes_cmd(
    probe: bool = typer.Option(False, "--probe", help="behavioral canary probes (paid on "
                                                     "real providers: needs --approve)"),
    approve: str | None = typer.Option(None, help="approval code printed by --dry-run"),
    dry_run: bool = typer.Option(False, "--dry-run", help="only print the probe estimate"),
    config_dir: str | None = None,
) -> None:
    """N5: fingerprint every component, revoke cells whose dependencies changed."""
    from certcascade.certificate.changes import check_changes, component_fingerprints
    from certcascade.certificate.fingerprint import CANARIES, FingerprintStore
    from certcascade.evalkit.estimate import ApprovalRequired, PlanItem, check_approval, estimate
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        if probe:
            avg = sum(len(c.prompt) for c in CANARIES) / len(CANARIES)
            est = estimate(rt.cfg, [PlanItem(e, "mc", len(CANARIES), avg)
                                    for e in rt.pipeline.executors])
            typer.echo(est.table())
            if dry_run:
                return
            try:
                check_approval(est, approve)
            except ApprovalRequired as e:
                typer.echo(str(e).splitlines()[0], err=True)
                raise typer.Exit(2) from None
        fps = component_fingerprints(rt.pipeline, probe, FingerprintStore(rt.db))
        rep = check_changes(rt.pipeline.registry, fps, rt.cfg.verifiers.verifiers)
    finally:
        rt.close()
    typer.echo(f"checked {len(rep.checked)} components ({'probe' if probe else 'metadata'})")
    if not rep.changed:
        typer.echo("no dependency changed; certificates stand")
    for comp, (old, new) in rep.changed.items():
        typer.echo(f"  CHANGED {comp}: {old} -> {new}; revoked {len(rep.revoked[comp])} cells")


@app.command()
def recertify(executor: str, workers: int = 4, config_dir: str | None = None) -> None:
    """N5: replay calibration prompts on a changed executor, carry labels over where the
    answer is equivalent, relabel only the flip set, re-test and reissue certificates."""
    from certcascade.certificate.recert import recertify as run_recert
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        if executor not in rt.pipeline.executors:
            typer.echo(f"unknown executor '{executor}'", err=True)
            raise typer.Exit(2)
        provider = rt.cfg.models.submodel(executor)[1].provider
        if rt.cfg.models.providers[provider].kind != "mock":
            typer.echo("replaying on a real provider is a paid job: run the label dry-run "
                       "for this executor first (CLAUDE.md) - refusing", err=True)
            raise typer.Exit(2)
        rep = run_recert(rt, executor, workers)
    finally:
        rt.close()
    typer.echo(f"replayed {rep.replayed} calibration items on {rep.executor}: carried "
               f"{rep.carried}, flip set {rep.flips} (labels needed), correctness changed "
               f"{rep.labels_changed}; label savings {rep.label_savings:.0%} vs full "
               f"relabeling; replay cost ${rep.replay_cost_usd:.4f}; verifier re-runs "
               f"{rep.verdicts_rerun}; carry-over {'on' if rep.carry_over else 'OFF'}")
    for fam, f in sorted(rep.families.items()):
        typer.echo(f"  {fam:<9} {'CERTIFIED' if f['certified'] else 'not certified'} "
                   f"n={f['n']} k={f['k']} p={f['p_value']:.4f} cuts {f['old_cuts']} -> "
                   f"{f['cuts']}{' verify' if f['verify'] else ''}")
    typer.echo(f"{rep.cells_issued} cells reissued (new epoch)")


@app.command(name="propose-update")
def propose_update_cmd(shift: float = 0.5, apply: bool = typer.Option(
        True, "--apply/--dry-run", help="apply if the gate passes"),
        config_dir: str | None = None) -> None:
    """N5 E5: propose more aggressive cut points; apply only if every family's certificate
    passes on the held-out validation split, else roll back."""
    import json
    from pathlib import Path

    from certcascade.calibration.cells import build_cells
    from certcascade.calibration.n1 import attach_verdicts
    from certcascade.certificate.changes import component_fingerprints
    from certcascade.certificate.gate import gate_update, merge, propose_shift
    from certcascade.core.ids import now_iso
    from certcascade.estimator import DifficultyEstimator
    from certcascade.estimator.features import Featurizer
    from certcascade.evalkit.calibrate_run import to_points
    from certcascade.evalkit.matrix import executor_order, load_matrix, load_verifier_matrix
    from certcascade.router.policy import CalibratedPolicy
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        art = Path(rt.cfg.settings.artifacts_dir)
        feat = Featurizer(art / "embeddings_cache.npz")
        est = DifficultyEstimator.load(art / "estimator.joblib", feat)
        old = CalibratedPolicy.load(art / "policy.json")
        val = to_points(est, load_matrix(rt.db, ["validation"], executor_order(rt.cfg)))
        attach_verdicts(val, load_verifier_matrix(rt.db))
        feat.save()
        new = propose_shift(old, shift)
        res = gate_update(new, val)
        for fam, r in sorted(res.families.items()):
            typer.echo(f"  {fam:<9} n={r['n']} k={r.get('k')} p={r.get('p_value', 1):.4f} "
                       f"{'CERTIFIED' if r['certified'] else 'FAILS'} cuts={r.get('cuts')}")
        typer.echo(("ACCEPTED: " if res.accepted else "PARTIAL/REJECTED: ") + res.reason)
        new = merge(old, new, res)
        rt.db.execute("INSERT INTO change_events (ts, kind, component, old_fp, new_fp, detail, "
                      "cells_revoked) VALUES (?,?,?,?,?,?,?)",
                      (now_iso(), "router_update", "policy", old.version, new.version,
                       json.dumps({"shift": shift, "accepted": res.accepted,
                                   "applied": bool(res.accepted_families) and apply,
                                   "families": res.families}), 0))
        if res.accepted_families and apply:
            new.meta["gated_update"]["shift"] = shift
            new.save(art / "policy.json")
            rt.pipeline._d_cache = None
            fps = component_fingerprints(rt.pipeline)
            cells = build_cells(new, val, fps)
            epoch = 1 + max([c.epoch for c in rt.pipeline.registry.list_cells()] or [0])
            for c in cells:
                c.epoch = epoch
                rt.pipeline.registry.reissue(c, f"gated router update {old.version} -> "
                                                f"{new.version}")
            rt.pipeline.registry.retire_except({c.key.cell_id for c in cells},
                                               f"superseded by gated update {new.version}")
            typer.echo(f"applied: policy {new.version}, {len(cells)} cells (epoch {epoch})")
    finally:
        rt.close()


@app.command(name="n5-stream")
def n5_stream_cmd(events: str = "E1,E2,E3,E4,E6", steps: int = 4000, t_change: int = 1000,
                  audit_rate: float = 0.05, config_dir: str | None = None,
                  seed: int = 7) -> None:
    """N5 E1-E6 stream experiments on the MOCK world (static vs N5 vs N5 with full
    relabeling): delivered excess over time, detection delay, labels, fail-safe cost."""
    from pathlib import Path

    from certcascade.calibration.n1 import attach_verdicts
    from certcascade.estimator import DifficultyEstimator
    from certcascade.estimator.features import Featurizer
    from certcascade.evalkit.calibrate_run import to_points
    from certcascade.evalkit.matrix import executor_order, load_matrix, load_verifier_matrix
    from certcascade.evalkit.n5_stream import format_stream, mock_world, run_stream
    from certcascade.router.policy import CalibratedPolicy
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        if any(rt.cfg.models.providers[sm.provider].kind != "mock"
               for _, sm in rt.cfg.models.all_submodels()):
            typer.echo("n5-stream runs on the mock world only (use runs/mockcheck/config)",
                       err=True)
            raise typer.Exit(2)
        art = Path(rt.cfg.settings.artifacts_dir)
        feat = Featurizer(art / "embeddings_cache.npz")
        est = DifficultyEstimator.load(art / "estimator.joblib", feat)
        pol = CalibratedPolicy.load(art / "policy.json")
        ex = executor_order(rt.cfg)

        def scored(splits):
            items = load_matrix(rt.db, splits, ex)
            preds = est.predict_many([x.item.question for x in items])
            return [(x.item, x.task_type, p.score, p.uncertainty)
                    for x, p in zip(items, preds, strict=True)]

        stream, cal = scored(["validation", "audit"]), scored(["calibration"])
        train = to_points(est, load_matrix(rt.db, ["train"], ex))
        attach_verdicts(train, load_verifier_matrix(rt.db))
        feat.save()
        world = mock_world(rt.cfg)
        rows = []
        for ev in events.split(","):
            for m in ("static", "N5", "N5-full", "N5-eproc"):
                rows.append(run_stream(pol, world, stream, cal, train, ev.strip(), m,
                                       t_change, steps, audit_rate=audit_rate, seed=seed))
        text = format_stream(rows, pol.meta["epsilon"])
        out = Path(rt.cfg.settings.runs_dir) / "n5_stream_report.md"
        out.write_text(text + "\n", encoding="utf-8")
        typer.echo(text)
        typer.echo(f"saved: {out}")
    finally:
        rt.close()


@app.command(name="evaluate-length")
def evaluate_length_cmd(resplits: int = 20, config_dir: str | None = None) -> None:
    """N4: output tokens and accuracy per length class + validity re-splits."""
    from pathlib import Path

    from certcascade.estimator import DifficultyEstimator
    from certcascade.estimator.features import Featurizer
    from certcascade.evalkit.length_eval import evaluate_length, format_length_report
    from certcascade.router.policy import CalibratedPolicy
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        art = Path(rt.cfg.settings.artifacts_dir)
        feat = Featurizer(art / "embeddings_cache.npz")
        est = DifficultyEstimator.load(art / "estimator.joblib", feat)
        pol = CalibratedPolicy.load(art / "policy.json")
        try:
            rep = evaluate_length(rt, est, pol, resplits)
        except RuntimeError as e:  # missing inputs: a clear message, not a traceback
            typer.echo(f"length evaluation not possible: {e}", err=True)
            raise typer.Exit(2) from None
        feat.save()
        text = format_length_report(rep, rt.cfg.policy.length_epsilon)
        out = Path(rt.cfg.settings.runs_dir) / "length_report.md"
        out.write_text(text + "\n", encoding="utf-8")
        typer.echo(text)
        typer.echo(f"saved: {out}")
    finally:
        rt.close()


@app.command()
def provider(name: str = "motapis", list_models: bool = typer.Option(True, "--list/--no-list"),
             ping: str | None = typer.Option(None, help="model id: send one tiny test message"),
             config_dir: str | None = None) -> None:
    """Check a configured provider: list its models (names only) and optionally ping one.
    The key is read from its env var / gitignored .env and is never printed."""
    import os
    import time

    import httpx

    from certcascade.config.dotenv import load_dotenv

    load_dotenv(".env")
    cfg = load_config(config_dir)
    p = cfg.models.providers.get(name)
    if p is None or p.kind != "openai_compatible":
        raise typer.BadParameter(f"'{name}' is not an openai_compatible provider in models.yaml")
    key = os.environ.get(p.api_key_env or "")
    if not key:
        typer.echo(f"{p.api_key_env} is not set. Put it in a gitignored .env file "
                   f"({p.api_key_env}=...) or run: setx {p.api_key_env} \"<key>\"", err=True)
        raise typer.Exit(2)
    headers = {"Authorization": f"Bearer {key}"}
    with httpx.Client(base_url=p.base_url, headers=headers, timeout=30) as c:
        if list_models:
            r = c.get("/models")
            if r.status_code != 200:
                typer.echo(f"GET /models -> HTTP {r.status_code}: {r.text[:200]}", err=True)
                raise typer.Exit(1)
            data = r.json().get("data", [])
            typer.echo(f"{len(data)} models at {p.base_url}:")
            for m in sorted(data, key=lambda m: str(m.get("id"))):
                extra = {k: m[k] for k in ("owned_by", "context_length", "pricing") if k in m}
                typer.echo(f"  {m.get('id')}  {extra if extra else ''}")
        if ping:
            t0 = time.perf_counter()
            r = c.post("/chat/completions", json={
                "model": ping, "max_tokens": 8, "temperature": 0,
                "messages": [{"role": "user", "content": "Reply with the single word: ok"}]})
            ms = (time.perf_counter() - t0) * 1000
            if r.status_code != 200:
                typer.echo(f"ping {ping} -> HTTP {r.status_code}: {r.text[:200]}", err=True)
                raise typer.Exit(1)
            d = r.json()
            reply = d["choices"][0]["message"]["content"]
            typer.echo(f"ping {ping}: {ms:.0f} ms, reply={reply!r}, "
                       f"usage={d.get('usage')}, reported model={d.get('model')}")


@app.command()
def report(run_id: str, config_dir: str | None = None) -> None:
    """Print the itemized summary of a past run."""
    from certcascade.ledger.report import format_summary, run_summary
    from certcascade.storage.db import Database

    cfg = load_config(config_dir)
    db = Database(cfg.settings.db_path)
    try:
        typer.echo(format_summary(run_summary(db, run_id)))
    finally:
        db.close()


@app.command()
def mcp(config_dir: str | None = None) -> None:
    """Run the MCP server over stdio (Claude Code: `claude mcp add cascade -- cascade mcp`)."""
    try:
        from certcascade.server.mcp_server import run_stdio
    except ImportError:
        typer.echo("the MCP SDK is missing: pip install 'certcascade[mcp]'", err=True)
        raise typer.Exit(2) from None
    run_stdio(config_dir)


@app.command()
def serve(config_dir: str | None = None, host: str | None = None, port: int | None = None) -> None:
    """Start the OpenAI-compatible API (UI arrives in U0/U1)."""
    import uvicorn

    from certcascade.runtime import build_runtime
    from certcascade.server.app import create_app

    rt = build_runtime(config_dir)
    rt.pipeline.start_run(meta={"mode": "serve"})
    if any(p.setup == "D" for p in rt.cfg.policy.profiles.values()):
        import time as _t

        t0 = _t.time()
        ok = rt.pipeline.warmup()
        typer.echo(f"setup D warm-up: {'ready' if ok else 'NO calibrated policy (falls back to A)'}"
                   f" in {_t.time() - t0:.1f}s")
    try:
        uvicorn.run(create_app(rt), host=host or rt.cfg.settings.host,
                    port=port or rt.cfg.settings.port)
    finally:
        rt.close()


@app.command()
def doctor(config_dir: str | None = None,
           network: bool = typer.Option(True, "--network/--offline",
                                        help="check provider reachability (free: lists models, "
                                             "never generates)")) -> None:
    """Check environment, config, keys (never printed), providers, DB, fingerprints, GPU."""
    import datetime as dt
    import os
    import shutil
    import sqlite3

    from certcascade.config.dotenv import load_dotenv
    from certcascade.config.secrets import get_key, key_source

    load_dotenv(".env")
    checks: dict[str, object] = {"python": sys.version.split()[0],
                                 "platform": platform.platform(), "certcascade": __version__}
    extras = {}
    for mod, extra in (("fastapi", "server"), ("litellm", "api"),
                       ("sentence_transformers", "estimator"), ("mcp", "mcp"),
                       ("keyring", "keyring"), ("datasets", "eval")):
        try:
            __import__(mod)
            extras[extra] = "installed"
        except ImportError:
            extras[extra] = "missing"
    checks["extras"] = extras
    try:
        cfg = load_config(config_dir)
        checks["config"] = "ok"
        checks["submodels"] = ", ".join(sm.id for _, sm in cfg.models.all_submodels())
        used = {sm.provider for _, sm in cfg.models.all_submodels()}
        for name, p in cfg.models.providers.items():
            if not p.api_key_env:
                continue
            src = key_source(p.api_key_env)
            checks[f"key:{name}"] = (f"set ({src})" if src != "missing" else
                                     "MISSING" + ("" if name in used else " (provider unused)"))
            if network and name in used and p.base_url and src != "missing":
                import httpx

                try:
                    r = httpx.get(p.base_url.rstrip("/") + "/models", timeout=10,
                                  headers={"Authorization": f"Bearer {get_key(p.api_key_env)}"})
                    checks[f"provider:{name}"] = (f"reachable ({len(r.json().get('data', []))} "
                                                  "models)" if r.status_code == 200
                                                  else f"HTTP {r.status_code}")
                except Exception as e:  # noqa: BLE001 - reported, never raised
                    checks[f"provider:{name}"] = f"unreachable ({type(e).__name__})"
        db_path = cfg.settings.db_path
        if os.path.exists(db_path):
            con = sqlite3.connect(db_path)
            try:
                checks["db"] = f"{db_path}: " + con.execute(
                    "PRAGMA quick_check").fetchone()[0]
                cells = dict(con.execute("SELECT state, COUNT(*) FROM cert_cells GROUP BY "
                                         "state").fetchall())
                checks["certificates"] = cells or "none (run `cascade calibrate`)"
                now = dt.datetime.now(dt.UTC)
                fresh = {}
                for _, sm in cfg.models.all_submodels():
                    row = con.execute("SELECT ts, method FROM fingerprints WHERE component=? "
                                      "ORDER BY rowid DESC LIMIT 1", (sm.id,)).fetchone()
                    if row:
                        age = (now - dt.datetime.fromisoformat(row[0])).total_seconds() / 3600
                        fresh[sm.id] = f"{row[1]} {age:.1f} h old" + (" (stale)" if age > 24
                                                                       else "")
                    else:
                        fresh[sm.id] = "never (run `cascade check-changes`)"
                checks["fingerprints"] = fresh
            except sqlite3.DatabaseError as e:
                checks["db"] = f"{db_path}: ERROR {e}"
            finally:
                con.close()
        else:
            checks["db"] = f"{db_path}: not created yet"
        art = os.path.join(cfg.settings.artifacts_dir, "policy.json")
        if os.path.exists(art):
            from pathlib import Path

            pol = json.loads(Path(art).read_text(encoding="utf-8"))
            used = {e for t in pol["tasks"].values() for e in t["executors"]}
            ids = {sm.id for _, sm in cfg.models.all_submodels()}
            checks["calibration"] = ("present" if used <= ids else
                                     f"MISMATCH: policy names {sorted(used - ids)} (ignored; "
                                     "recalibrate)")
            if used <= ids and cfg.policy.profiles["cascade"].setup == "A":
                checks["calibration"] = ("present, NOT SERVED: profile 'cascade' is setup A "
                                         "(strong-only); set `setup: D` in policy.yaml")
        else:
            checks["calibration"] = "none (strong-only until `cascade calibrate`)"
    except CascadeError as e:
        checks["config"] = f"ERROR: {e}"
    try:
        import pynvml  # type: ignore[import-not-found]
        pynvml.nvmlInit()
        checks["gpu"] = pynvml.nvmlDeviceGetName(pynvml.nvmlDeviceGetHandleByIndex(0))
    except Exception:
        checks["gpu"] = ("nvidia-smi present; install extra 'gpu' for energy"
                         if shutil.which("nvidia-smi") else "no NVIDIA GPU detected")
    typer.echo(json.dumps(checks, indent=2, default=str))


if __name__ == "__main__":
    app()
