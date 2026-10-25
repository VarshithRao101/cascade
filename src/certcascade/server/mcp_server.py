"""MCP server (docs/10 §3): CASCADE as a risk-typed tool for Claude Code, Antigravity and
other MCP clients. Built on the official MCP Python SDK (v2 `MCPServer`); stdio by default.

Tools: cascade_ask, cascade_route_preview, cascade_certificates, cascade_explain,
cascade_ledger_summary. Resources: cascade://certificates, cascade://config/models,
cascade://ledger/latest.
Every answer carries its certificate (state, ε, δ, epoch) so the calling agent can decide
whether to trust it without re-checking. Nothing is ever written to stdout except the
protocol: logs go to stderr. API keys are never returned by any tool or resource.
"""

from __future__ import annotations

import json
from typing import Any

from certcascade.core.ids import new_id
from certcascade.core.types import Message, Overrides, TaskRequest

INSTRUCTIONS = (
    "CASCADE routes a question to the cheapest model whose error is certified (risk <= "
    "epsilon with probability >= 1 - delta), verifies and escalates when needed, and returns "
    "the answer with its certificate. assurance='certified' means the answer came through a "
    "certified cell; 'low' means it did not (treat it like an unverified answer). Use "
    "cascade_route_preview to see the plan for free before spending."
)


def build_server(rt) -> Any:
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    from certcascade import __version__
    from certcascade.ledger.report import run_summary

    srv = MCPServer(name="cascade", title="CASCADE", version=__version__,
                    instructions=INSTRUCTIONS, log_level="WARNING")

    @srv.tool(description="Answer a question through CASCADE. Returns the answer, its "
                          "assurance and certificate, the tier used, cost and a trace id.")
    def cascade_ask(question: str, session_id: str | None = None, detailed: bool = False,
                    epsilon: float | None = None, task_hint: str | None = None,
                    depends_on: list[str] | None = None) -> dict:
        if epsilon is not None and abs(epsilon - rt.cfg.policy.profiles["cascade"].epsilon) > 1e-12:
            raise ToolError(f"CASCADE is certified at eps "
                             f"{rt.cfg.policy.profiles['cascade'].epsilon}; per-request eps "
                             "is not supported")
        req = TaskRequest(query_id=new_id("q"), session_id=session_id, source="mcp",
                          messages=[Message(role="user", content=question)],
                          overrides=Overrides(epsilon=epsilon, detailed=detailed,
                                              task_hint=task_hint,  # type: ignore[arg-type]
                                              depends_on=depends_on or []))
        r = rt.pipeline.handle(req)
        return {"answer": r.text, "assurance": r.assurance,
                "certificate": r.certificate.model_dump(), "tier": r.tier,
                "executor": r.executor_id, "escalations": r.escalations,
                "cost_usd": r.cost_usd, "cost_terms": r.cost_terms,
                "latency_ms": round(r.latency_ms, 1), "trace_id": r.trace_id,
                "answer_certificate": r.answer_certificate}

    @srv.tool(description="Check whether an earlier CASCADE answer is still valid: its "
                          "answer certificate may have been revoked (model swap, drift, a "
                          "revoked earlier answer it depended on) and corrected.")
    def cascade_check_answer(cert_id: str) -> dict:
        from certcascade.certificate import answer_cert

        st = answer_cert.status(rt.db, cert_id)
        if st is None:
            raise ToolError(f"unknown answer certificate '{cert_id}'")
        return st

    @srv.tool(description="Preview the route for a question without running any model: "
                          "difficulty estimate, planned executor and verifier, certificate "
                          "state of the cell. Near-free.")
    def cascade_route_preview(question: str, task_hint: str | None = None) -> dict:
        return rt.pipeline.preview(question, task_hint)

    @srv.tool(description="Summary of certificate cells: counts per state and the cells "
                          "(optionally filtered by state, e.g. CERTIFIED or REVOKED).")
    def cascade_certificates(state: str | None = None) -> dict:
        return _certificates(rt, state)

    @srv.tool(description="Readable explanation of how a previous cascade_ask was routed "
                          "(stages, decisions, verification, escalations, costs).")
    def cascade_explain(trace_id: str) -> dict:
        evs = rt.trace.events(trace_id)
        if not evs:
            raise ToolError(f"unknown trace id '{trace_id}' (traces live in this process)")
        return {"trace_id": trace_id, "steps": [_line(e) for e in evs]}

    @srv.tool(description="Cost summary of a run (default: the current one): cost by term, "
                          "tokens and latency.")
    def cascade_ledger_summary(run_id: str | None = None) -> dict:
        rid = run_id or rt.pipeline.run_id
        if not rid:
            return {"error": "no run yet: ask something first"}
        return run_summary(rt.db, rid)

    @srv.resource("cascade://certificates", mime_type="application/json",
                  description="All certificate cells")
    def res_certificates() -> str:
        return json.dumps(_certificates(rt, None))

    @srv.resource("cascade://config/models", mime_type="application/json",
                  description="Tiers and models (no keys: only the env-var names)")
    def res_models() -> str:
        return rt.cfg.models.model_dump_json()

    @srv.resource("cascade://ledger/latest", mime_type="application/json",
                  description="Ledger summary of the current run")
    def res_ledger() -> str:
        rid = rt.pipeline.run_id
        return json.dumps(run_summary(rt.db, rid) if rid else {"note": "no run yet"})

    return srv


def _certificates(rt, state: str | None) -> dict:
    cells = rt.pipeline.registry.list_cells(state)
    counts: dict[str, int] = {}
    for c in rt.pipeline.registry.list_cells():
        counts[c.state] = counts.get(c.state, 0) + 1
    return {"counts": counts, "cells": [
        {"cell": c.key.cell_id, "state": c.state, "epsilon": c.epsilon, "delta": c.delta,
         "n": c.n, "k": c.k, "epoch": c.epoch, "revoke_reason": c.revoke_reason}
        for c in cells]}


def _line(e) -> str:
    d = e.data
    if e.type == "estimate":
        return f"S2 estimate: score {d.get('score')} ±{d.get('u')} task {d.get('task')}"
    if e.type == "route.decision":
        return f"S5 route: tier {d.get('tier')} - {d.get('reason')}"
    if e.type == "verify.result":
        return f"S7 verify: {d.get('verifier')} on {d.get('executor')} -> " \
               f"{'PASS' if d.get('passed') else 'FAIL'}"
    if e.type == "escalate":
        return f"S7 escalate: {d.get('from_executor')} -> {d.get('to_executor')}"
    if e.type == "failsafe":
        return f"S5 fail-safe: {d.get('from_cell')} -> {d.get('to_cell')} ({d.get('reason')})"
    if e.type == "ledger.delta":
        return f"S11 cost: ${d.get('cost_usd', 0):.6f} {d.get('terms')}"
    if e.type in ("stage.skip",):
        return f"{e.stage} skipped: {d.get('reason')}"
    return f"{e.stage or ''} {e.type}: " + ", ".join(f"{k}={v}" for k, v in list(d.items())[:4])


def run_stdio(config_dir: str | None = None) -> None:
    import logging
    import sys

    from certcascade.runtime import build_runtime

    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    rt = build_runtime(config_dir)
    try:
        # Answer the MCP handshake immediately (clients time out on slow starts); the
        # estimator loads in the background and the first tool call waits only if needed.
        import threading

        threading.Thread(target=rt.pipeline.warmup, daemon=True, name="warmup").start()
        build_server(rt).run("stdio")
    finally:
        rt.close()
