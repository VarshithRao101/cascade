"""Request pipeline S0–S11 (docs/06 §3).

P0 implements Setup A (strong-only) end to end. Stages that later phases fill in are
present as explicit, traced stubs so the Route Rail and ledger already have their final
shape: S1 pre-filter (P5), S3a/S3b break-even (P5), S2 estimator (P2), S4 session (P5),
S7 verify (P4), S8 workspace (P5), S10 concise length policy (P3).
"""

from __future__ import annotations

import json
import time

from certcascade.certificate.registry import SqliteCellRegistry
from certcascade.concise.style import system_prompt
from certcascade.config.loader import config_hash
from certcascade.config.schema import CascadeConfig
from certcascade.core.flags import Flags
from certcascade.core.ids import now_iso, sha
from certcascade.core.ids import run_id as new_run_id
from certcascade.core.interfaces import Executor, Verifier
from certcascade.core.types import (
    CascadeResponse,
    CellKey,
    CertificateSummary,
    CostRow,
    ExecResult,
    ExecTask,
    Message,
    RouteDecision,
    TaskRequest,
)
from certcascade.ledger.costs import Pricer
from certcascade.ledger.ledger import Ledger
from certcascade.pipeline.trace import TraceCollector
from certcascade.storage.db import Database

MAX_CONTINUATIONS = 3
CONTINUE_PROMPT = (
    "Continue exactly where you stopped. Do not repeat anything already written, "
    "do not add a preamble."
)


class Pipeline:
    def __init__(
        self,
        cfg: CascadeConfig,
        db: Database,
        executors: dict[str, Executor],
        verifiers: dict[str, Verifier],
        registry: SqliteCellRegistry,
        ledger: Ledger,
        pricer: Pricer,
        trace: TraceCollector,
    ) -> None:
        self.cfg = cfg
        self.db = db
        self.executors = executors
        self.verifiers = verifiers
        self.registry = registry
        self.ledger = ledger
        self.pricer = pricer
        self.trace = trace
        self.flags = Flags(cfg.policy.flags)
        self.run_id: str | None = None

    # ------------------------------------------------------------------ runs
    def start_run(
        self, setup: str = "A", profile: str = "cascade", meta: dict | None = None
    ) -> str:
        rid = new_run_id()
        fps = {eid: ex.fingerprint() for eid, ex in self.executors.items()}
        self.db.execute(
            "INSERT INTO runs (run_id, started_at, setup, profile, config_hash, price_version, "
            "flags, fingerprints, meta) VALUES (?,?,?,?,?,?,?,?,?)",
            (rid, now_iso(), setup, profile, config_hash(self.cfg), self.pricer.version,
             json.dumps(self.flags.snapshot()), json.dumps(fps), json.dumps(meta or {})))
        self.run_id = rid
        return rid

    def finish_run(self) -> None:
        if self.run_id:
            self.db.execute("UPDATE runs SET finished_at=? WHERE run_id=?",
                            (now_iso(), self.run_id))

    # --------------------------------------------------------------- request
    def handle(self, req: TaskRequest) -> CascadeResponse:
        rid = self.run_id or self.start_run(meta={"auto": True})
        q = req.query_id
        profile = self.cfg.policy.profiles.get(req.profile, self.cfg.policy.profiles["cascade"])
        if profile.setup != "A":
            raise NotImplementedError("P0 implements Setup A only; Setup D arrives in P2+")
        rows: list[CostRow] = []
        t0 = time.perf_counter()
        tr = self.trace

        tr.event(q, "stage.start", "S0", source=req.source, profile=req.profile)

        # S1 pre-filter (stub until P5): measured, zero-cost router row.
        s1 = time.perf_counter()
        tr.event(q, "stage.end", "S1", result="pass", note="prefilter stub (P5)")
        rows.append(self._row(rid, req, "S1", "prefilter", "router",
                              latency_ms=(time.perf_counter() - s1) * 1000))

        # S3a / S2 / S3b / S4: not used by Setup A.
        for st, why in (("S3a", "break-even gate (P5)"), ("S2", "estimator (P2)"),
                        ("S3b", "post-estimator break-even (P5)"), ("S4", "session (P5)")):
            tr.event(q, "stage.skip", st, reason=f"setup A; {why}")

        # S5 route: Setup A always uses the first submodel of the strong tier.
        strong = self.cfg.policy.strong_tier
        sm = self.cfg.models.tiers[strong].submodels[0]
        verifier_id = self.cfg.verifiers.pairing.get(sm.id, "none")
        task_type = req.overrides.task_hint or str(req.meta.get("task_type", "other"))
        key = CellKey(task_type=task_type, executor_id=sm.id, verifier_id=verifier_id, band="all")
        cell = self.registry.lookup(key)
        decision = RouteDecision(cell=key, cell_state=cell.state, tier=strong,
                                 reason="setup A: strong-only")
        tr.event(q, "route.decision", "S5", **decision.model_dump(mode="json"))
        tr.event(q, "cell.state", "S5", cell_id=key.cell_id, state=cell.state)

        # S6 execute (+ truncation guard).
        messages = [Message(role="system", content=system_prompt(req.overrides.detailed)),
                    *req.messages]
        task = ExecTask(query_id=q, messages=messages, meta=dict(req.meta))
        result, gen_rows = self._execute_with_guard(rid, req, sm.id, sm.model, task, key)
        rows += gen_rows

        # S7 verify: Setup A delivers the strong answer without verification.
        tr.event(q, "stage.skip", "S7", reason="setup A delivers strong answer unverified")
        tr.event(q, "stage.skip", "S8", reason="workspace (P5)")
        tr.event(q, "stage.end", "S9", accepted=True, reason="setup A")
        tr.event(q, "concise.final", "S10", length_class=None, note="length policy (P3)")

        # S11 ledger.
        self.ledger.write(rows)
        cost_terms: dict[str, float] = {}
        for r in rows:
            cost_terms[r.cost_term] = cost_terms.get(r.cost_term, 0.0) + r.cost_usd
        total_cost = sum(cost_terms.values())
        overhead_ms = (time.perf_counter() - t0) * 1000
        latency = overhead_ms + sum(r.latency_ms for r in rows if r.cost_term == "generation")
        tr.event(q, "ledger.delta", "S11", cost_usd=total_cost, terms=cost_terms)
        assurance = "certified" if cell.state == "CERTIFIED" else "low"
        resp = CascadeResponse(
            query_id=q, text=result.text, assurance=assurance,
            certificate=CertificateSummary(cell_id=key.cell_id, state=cell.state,
                                           epsilon=cell.epsilon, delta=cell.delta,
                                           epoch=cell.epoch),
            tier=strong, executor_id=sm.id, escalations=0, cost_usd=total_cost,
            cost_terms=cost_terms, tokens_in=sum(r.tokens_in for r in rows),
            tokens_out=sum(r.tokens_out for r in rows), latency_ms=latency, trace_id=q,
        )
        tr.event(q, "done", "S11", assurance=assurance, latency_ms=latency)
        return resp

    # --------------------------------------------------------------- helpers
    def _execute_with_guard(self, rid, req, executor_id, model_name, task, key):
        """Run once; if finish_reason == 'length', continue (bounded) and stitch (docs/06 S6)."""
        ex = self.executors[executor_id]
        rows: list[CostRow] = []
        text = ""
        result: ExecResult | None = None
        for i in range(MAX_CONTINUATIONS + 1):
            meta = dict(task.meta)
            msgs = task.messages
            if i > 0:
                meta.update(continuation=True, continuation_done=len(text))
                msgs = [*task.messages, Message(role="assistant", content=text),
                        Message(role="user", content=CONTINUE_PROMPT)]
            self.trace.event(task.query_id, "exec.start", "S6", executor=executor_id, round=i)
            result = ex.run(task.model_copy(update={"meta": meta, "messages": msgs}))
            text += result.text
            cost = self.pricer.cost(executor_id, result.tokens_in, result.tokens_out,
                                    result.cached_tokens)
            rows.append(self._row(
                rid, req, "S6", "executor", "generation", executor_id=executor_id,
                model_name=model_name, model_fingerprint=result.model_fingerprint,
                tokens_in=result.tokens_in, tokens_out=result.tokens_out,
                cached_tokens=result.cached_tokens, cost_usd=cost,
                latency_ms=result.latency_ms, cell_id=key.cell_id,
                prompt_hash=sha(json.dumps([m.model_dump() for m in task.messages])),
                extra={"round": i, "finish_reason": result.finish_reason}))
            self.trace.event(task.query_id, "exec.end", "S6", executor=executor_id, round=i,
                             finish_reason=result.finish_reason, tokens_out=result.tokens_out)
            if result.finish_reason != "length":
                break
        assert result is not None
        if result.finish_reason == "length":
            self.trace.event(task.query_id, "error", "S6", reason="truncation guard exhausted")
        return result.model_copy(update={"text": text}), rows

    def _row(self, rid: str, req: TaskRequest, stage: str, component: str, term: str,
             **kw) -> CostRow:
        return CostRow(run_id=rid, query_id=req.query_id, session_id=req.session_id,
                       turn=req.turn, stage=stage, component=component, cost_term=term,
                       price_version=self.pricer.version, **kw)
