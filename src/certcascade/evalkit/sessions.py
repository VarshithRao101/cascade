"""N2 real multi-turn data and the measured switch matrix (D-126; docs/03 N2, docs/11 §1).

Sessions come from CoQA (conversational QA over a story; short gold answers, graded by the
official token-F1 >= 0.5 rule). For every sampled session and executor:
  own run    - the executor answers turns 1..T with ITS OWN earlier answers as history;
  switch     - for each ordered pair (A, B), B answers ONE turn t (2..T, fixed per session/pair)
               with A's history: the handoff a session-level router would make.
Drift(A -> B) = P(B wrong at t after the handoff AND B right at t with its own history): the
"answer spoiled by the switch" rate that `calibration/session_fit.SessionWorld` needs. Pairs are
averaged into drift_down (B weaker than A) and drift_up (B stronger), with Wilson intervals.
Properties (as labels.py): dry-run estimate + approval for paid plans, resumable, ledgered.
"""

from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import math
import random
import re
import string
import threading
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from certcascade.concise.style import SHARED_PREPROMPT
from certcascade.core.errors import ExecutorError, QuotaExhaustedError
from certcascade.core.ids import now_iso, sha
from certcascade.core.types import CostRow, ExecTask, Message
from certcascade.evalkit.estimate import Estimate, PlanItem, check_approval, estimate
from certcascade.ledger.costs import Pricer
from certcascade.pipeline.execution import execute_with_guard
from certcascade.runtime import Runtime

RAW = "raw/coqa_sessions.jsonl"
LOCK = "SESSIONS.lock"
SEED = 20261101
SPLIT_SHARE = {"measure": 0.6, "test": 0.4}  # test stays frozen for a later session study
FORMAT = ("Answer each question about the story in as few words as possible (a short phrase, "
          "'yes', 'no' or 'unknown'). No explanation.")
PROMPT_HASH = sha(json.dumps({"pre": SHARED_PREPROMPT, "fmt": FORMAT}, sort_keys=True))
F1_PASS = 0.5


@dataclass
class Session:
    id: str
    story: str
    turns: list[tuple[str, str]]  # (question, gold answer)


# ---------------------------------------------------------------- data
def pull_coqa(data_dir: str | Path = "data") -> Path:
    """CoQA validation (500 stories) -> data/raw/coqa_sessions.jsonl; freezes the split."""
    from datasets import load_dataset

    rows = load_dataset("stanfordnlp/coqa", split="validation")
    out = Path(data_dir) / RAW
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for i, r in enumerate(rows):
            turns = list(zip(r["questions"], r["answers"]["input_text"], strict=True))
            f.write(json.dumps({"id": f"coqa-{i:03d}-{r['source']}", "story": r["story"],
                                "turns": turns}) + "\n")
    _freeze(load_sessions(data_dir=data_dir, split=None), Path(data_dir))
    return out


def _assign(ids: list[str]) -> dict[str, list[str]]:
    rng = random.Random(SEED)
    ids = sorted(ids)
    rng.shuffle(ids)
    cut = round(len(ids) * SPLIT_SHARE["measure"])
    return {"measure": sorted(ids[:cut]), "test": sorted(ids[cut:])}


def _hash(ids: list[str]) -> str:
    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()[:16]


def _freeze(sessions: list[Session], d: Path) -> None:
    splits = _assign([s.id for s in sessions])
    lock = {"source": "stanfordnlp/coqa validation", "seed": SEED, "n": len(sessions),
            "hashes": {k: _hash(v) for k, v in splits.items()},
            "sizes": {k: len(v) for k, v in splits.items()}}
    p = d / LOCK
    if p.exists() and json.loads(p.read_text("utf-8"))["hashes"] != lock["hashes"]:
        raise RuntimeError("CoQA session splits differ from SESSIONS.lock; refusing (frozen)")
    p.write_text(json.dumps(lock, indent=2, sort_keys=True), encoding="utf-8")


def load_sessions(split: str | None = "measure", data_dir: str | Path = "data") -> list[Session]:
    d = Path(data_dir)
    out = [Session(r["id"], r["story"], [tuple(t) for t in r["turns"]])
           for r in map(json.loads, (d / RAW).read_text("utf-8").splitlines()) if r]
    if split is None:
        return out
    ids = set(_assign([s.id for s in out])[split])
    lock = json.loads((d / LOCK).read_text("utf-8"))
    if _hash(sorted(ids)) != lock["hashes"][split]:
        raise RuntimeError(f"sessions/{split}: split does not match SESSIONS.lock")
    return [s for s in out if s.id in ids]


def sample_sessions(sessions: list[Session], n: int, turns: int) -> list[Session]:
    """First n sessions (seeded order) that have at least `turns` turns, cut to `turns`."""
    pool = sorted((s for s in sessions if len(s.turns) >= turns), key=lambda s: s.id)
    random.Random(SEED + 1).shuffle(pool)
    return [Session(s.id, s.story, s.turns[:turns]) for s in pool[:n]]


# ---------------------------------------------------------------- grading
def _norm(s: str) -> list[str]:
    s = s.lower()
    s = "".join(ch for ch in s if ch not in set(string.punctuation))
    s = re.sub(r"\b(a|an|the)\b", " ", s)
    return s.split()


def f1(pred: str, gold: str) -> float:
    p, g = _norm(pred), _norm(gold)
    if not p or not g:
        return float(p == g)
    common = sum((Counter(p) & Counter(g)).values())
    if common == 0:
        return 0.0
    prec, rec = common / len(p), common / len(g)
    return 2 * prec * rec / (prec + rec)


def grade_turn(pred: str, gold: str) -> bool:
    line = (pred or "").strip().splitlines()[0] if (pred or "").strip() else ""
    return f1(line, gold) >= F1_PASS


# ---------------------------------------------------------------- prompts
def messages(s: Session, turn: int, history: list[str]) -> list[Message]:
    """Messages for answering turn `turn` (1-based) with `history` = answers to turns < turn."""
    msgs = [Message(role="system", content=f"{SHARED_PREPROMPT}\n{FORMAT}")]
    for t in range(1, turn + 1):
        q = s.turns[t - 1][0]
        msgs.append(Message(role="user", content=f"Story:\n{s.story}\n\nQuestion: {q}"
                            if t == 1 else f"Question: {q}"))
        if t < turn:
            msgs.append(Message(role="assistant", content=history[t - 1]))
    return msgs


def switch_turn(session_id: str, a: str, b: str, turns: int) -> int:
    h = int(hashlib.sha256(f"{session_id}|{a}|{b}".encode()).hexdigest(), 16)
    return 2 + h % (turns - 1)


# ---------------------------------------------------------------- plan + collection
def plan_for(rt: Runtime, sessions: list[Session], executors: list[str], turns: int) -> Estimate:
    if not sessions:
        return estimate(rt.cfg, [])
    avg_story = sum(len(s.story) for s in sessions) / len(sessions)
    avg_hist = 40 * turns / 2  # ASSUMPTION: ~40 chars per question + short answer
    k = len(executors)
    plan = [PlanItem(ex, "factual", len(sessions) * turns, avg_story + avg_hist)
            for ex in executors]
    plan += [PlanItem(ex, "factual", len(sessions) * (k - 1), avg_story + avg_hist)
             for ex in executors]  # each executor is the receiver B for k-1 handoffs
    return estimate(rt.cfg, plan)


@dataclass
class SessionSummary:
    run_id: str
    done: int = 0
    skipped: int = 0
    errors: int = 0
    cost_usd: float = 0.0
    error_samples: list[str] = field(default_factory=list)
    quota_exhausted: str | None = None


def _existing(rt: Runtime) -> dict[tuple[str, str, int, str], str]:
    return {(r[0], r[1], r[2], r[3]): r[4] for r in rt.db.query(
        "SELECT session_id, executor_id, turn, prefix_executor, text FROM session_labels "
        "WHERE prompt_hash=?", (PROMPT_HASH,))}


def collect_session_labels(rt: Runtime, sessions: list[Session], executors: list[str],
                           turns: int, approve: str | None = None,
                           workers: int = 4) -> SessionSummary:
    est = plan_for(rt, sessions, executors, turns)
    check_approval(est, approve)
    rid = rt.pipeline.start_run(setup="SESSION_LABEL", meta={
        "sessions": len(sessions), "turns": turns, "executors": executors,
        "estimate_usd": est.total_usd, "prompt_hash": PROMPT_HASH})
    pricer = Pricer(rt.cfg.prices)
    have = _existing(rt)
    summ = SessionSummary(run_id=rid)
    lock = threading.Lock()
    abort = threading.Event()

    def call(s: Session, ex_id: str, turn: int, prefix: str, history: list[str]) -> str | None:
        key = (s.id, ex_id, turn, prefix)
        if key in have:
            with lock:
                summ.skipped += 1
            return have[key]
        if abort.is_set():
            return None
        q, gold = s.turns[turn - 1]
        task = ExecTask(query_id=f"{s.id}|{ex_id}|t{turn}|{prefix}",
                        messages=messages(s, turn, history), max_tokens=256,
                        meta={"answer": gold, "difficulty": 3.0})  # mock-only hints
        try:
            res, rounds = execute_with_guard(rt.pipeline.executors[ex_id], task)
        except QuotaExhaustedError as e:
            with lock:
                summ.errors += 1
                summ.quota_exhausted = e.key_env or "unknown key"
            abort.set()
            return None
        except ExecutorError as e:
            with lock:
                summ.errors += 1
                if len(summ.error_samples) < 5:
                    summ.error_samples.append(str(e)[:200])
            return None
        costs = [pricer.cost(ex_id, r.tokens_in, r.tokens_out, r.cached_tokens) for r in rounds]
        rt.ledger.write([CostRow(
            run_id=rid, query_id=task.query_id, stage="LABEL", component="session_labels",
            cost_term="generation", executor_id=ex_id, model_fingerprint=r.model_fingerprint,
            tokens_in=r.tokens_in, tokens_out=r.tokens_out, cached_tokens=r.cached_tokens,
            cost_usd=c, latency_ms=r.latency_ms, price_version=pricer.version,
            prompt_hash=PROMPT_HASH, extra={"round": i}) for i, (r, c) in
            enumerate(zip(rounds, costs, strict=True))])
        text = res.text or ""
        rt.db.execute("INSERT OR REPLACE INTO session_labels VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (s.id, ex_id, turn, prefix, PROMPT_HASH, text, int(grade_turn(text, gold)),
                       res.tokens_in, res.tokens_out, sum(costs), res.latency_ms, rid, now_iso()))
        with lock:
            summ.done += 1
            summ.cost_usd += sum(costs)
        return text

    def own(job: tuple[Session, str]) -> None:
        s, ex = job
        hist: list[str] = []
        for t in range(1, turns + 1):
            ans = call(s, ex, t, ex, hist)
            if ans is None:
                return  # later turns need this answer as history; retry next run
            hist.append(ans)

    def switch(job: tuple[Session, str, str]) -> None:
        s, a, b = job
        t = switch_turn(s.id, a, b, turns)
        hist = [have.get((s.id, a, i, a)) for i in range(1, t)]
        if any(h is None for h in hist):
            return  # A's own run is incomplete
        call(s, b, t, a, hist)

    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(own, [(s, ex) for s in sessions for ex in executors]))
    have = _existing(rt)  # own answers are the switch histories
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(switch, [(s, a, b) for s in sessions for a in executors
                               for b in executors if a != b]))
    rt.pipeline.finish_run()
    return summ


# ---------------------------------------------------------------- switch matrix
def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, mid - half), min(1.0, mid + half)


@dataclass
class SwitchMatrix:
    order: list[str]
    pairs: dict[tuple[str, str], dict] = field(default_factory=dict)
    own_accuracy: dict[str, float] = field(default_factory=dict)
    drift_down: float = 0.0
    drift_up: float = 0.0
    n_down: int = 0
    n_up: int = 0


def switch_matrix(rt: Runtime, executors: list[str], sessions: list[Session],
                  turns: int) -> SwitchMatrix:
    order = [sm.id for _, sm in rt.cfg.models.all_submodels() if sm.id in executors]
    rows = {(r[0], r[1], r[2], r[3]): int(r[4]) for r in rt.db.query(
        "SELECT session_id, executor_id, turn, prefix_executor, correct FROM session_labels "
        "WHERE prompt_hash=?", (PROMPT_HASH,))}
    m = SwitchMatrix(order=order)
    for ex in order:
        own = [v for (sid, e, t, p), v in rows.items() if e == ex and p == ex]
        m.own_accuracy[ex] = sum(own) / len(own) if own else float("nan")
    down, up = [0, 0], [0, 0]  # [spoiled, n] pooled over pairs
    for a in order:
        for b in order:
            if a == b:
                continue
            spoiled = fixed = n = 0
            for s in sessions:
                t = switch_turn(s.id, a, b, turns)
                sw, ow = rows.get((s.id, b, t, a)), rows.get((s.id, b, t, b))
                if sw is None or ow is None:
                    continue
                n += 1
                spoiled += int(ow == 1 and sw == 0)
                fixed += int(ow == 0 and sw == 1)
            lo, hi = _wilson(spoiled, n)
            m.pairs[(a, b)] = {"n": n, "spoiled": spoiled, "fixed": fixed,
                               "drift": spoiled / n if n else float("nan"), "ci": (lo, hi)}
            tgt = down if order.index(b) < order.index(a) else up
            tgt[0] += spoiled
            tgt[1] += n
    m.drift_down, m.n_down = (down[0] / down[1] if down[1] else 0.0), down[1]
    m.drift_up, m.n_up = (up[0] / up[1] if up[1] else 0.0), up[1]
    return m


def format_matrix(m: SwitchMatrix, date: str) -> str:
    lines = [f"# N2 switch matrix (CoQA, MEASURED {date})", "",
             "Own-history accuracy: " + ", ".join(f"{e} {a:.1%}" for e, a in
                                                   m.own_accuracy.items()), "",
             "| handoff A -> B | n | spoiled (B right alone, wrong after A) | fixed | drift "
             "| 95% CI |", "|---|---|---|---|---|---|"]
    for (a, b), r in m.pairs.items():
        lines.append(f"| {a} -> {b} | {r['n']} | {r['spoiled']} | {r['fixed']} | "
                     f"{r['drift']:.1%} | {r['ci'][0]:.1%}-{r['ci'][1]:.1%} |")
    lines += ["", f"drift_down (to a weaker executor) = {m.drift_down:.3f} (n={m.n_down}); "
                  f"drift_up (to a stronger one) = {m.drift_up:.3f} (n={m.n_up})",
              "policy.yaml: session_drift_down: "
              f"{m.drift_down:.3f}, session_drift_up: {m.drift_up:.3f}, "
              f"session_drift_source: \"switch-matrix {date}\""]
    return "\n".join(lines) + "\n"
