"""FastAPI app: OpenAI-compatible endpoint + CASCADE extension API (docs/10 §2, docs/09 §8).

Auth: if the env var CASCADE_LOCAL_TOKEN is set, every request must carry
`Authorization: Bearer <token>`. The server binds to 127.0.0.1 by default (docs/22 §2).
Streaming follows "verify-then-stream" (D-017): the answer is produced and accepted first,
then streamed as OpenAI chunks.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from certcascade import __version__
from certcascade.core.errors import CascadeError
from certcascade.core.ids import new_id
from certcascade.core.types import Message, Overrides, TaskRequest
from certcascade.ledger.report import run_summary, serving_overview
from certcascade.runtime import Runtime


class ChatMessage(BaseModel):
    # 'developer' is the newer OpenAI name for 'system'; content may be a list of parts
    # (OpenAI format used by Cline, Continue, LangChain). Only text parts are supported.
    role: Literal["system", "developer", "user", "assistant", "tool"]
    content: str | list[dict]

    def text(self) -> str:
        if isinstance(self.content, str):
            return self.content
        bad = sorted({str(p.get("type")) for p in self.content if p.get("type") != "text"})
        if bad:
            raise HTTPException(status_code=422, detail=f"unsupported content part type(s) "
                                                        f"{bad}: CASCADE accepts text only")
        return "\n".join(str(p.get("text", "")) for p in self.content)


class CascadeExt(BaseModel):
    epsilon: float | None = Field(None, gt=0.0, lt=1.0)
    detailed: bool = False
    session_id: str | None = None
    task_hint: str | None = None
    depends_on: list[str] = Field(default_factory=list)  # D-106: parent answer certificates


class ChatRequest(BaseModel):
    model: str = "cascade"
    messages: list[ChatMessage] = Field(min_length=1)
    stream: bool = False
    max_tokens: int | None = Field(None, ge=1)
    temperature: float | None = None
    cascade: CascadeExt | None = None
    metadata: dict | None = None  # eval-only hooks (e.g. mock gold answers)


class KeyBody(BaseModel):
    name: str
    value: str = Field(min_length=8, max_length=4096)


def check_epsilon(rt: Runtime, profile: str, epsilon: float | None) -> None:
    """A per-request epsilon is NOT applied by the pipeline (certificates are calibrated per
    profile). Refuse a value that differs from the profile's instead of silently ignoring a
    risk parameter (hardcore test 2026-10-07)."""
    if epsilon is None:
        return
    have = rt.cfg.policy.profiles[profile].epsilon
    if abs(epsilon - have) > 1e-12:
        offer = ", ".join(f"{k} (eps {v.epsilon})" for k, v in rt.cfg.policy.profiles.items())
        raise HTTPException(status_code=422, detail=f"profile '{profile}' is certified at eps "
                                                    f"{have}; per-request eps is not supported. "
                                                    f"Choose a model/profile: {offer}")


def allowed_hosts() -> list[str]:
    """Host headers the server answers to (DNS-rebinding guard). Extra names, e.g. for LAN
    use, come from CASCADE_ALLOWED_HOSTS (comma-separated)."""
    extra = [h.strip() for h in os.environ.get("CASCADE_ALLOWED_HOSTS", "").split(",")
             if h.strip()]
    return ["127.0.0.1", "localhost", "[::1]", "testserver", *extra]


def create_app(rt: Runtime) -> FastAPI:
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    app = FastAPI(title="CASCADE", version=__version__)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts())
    token = os.environ.get("CASCADE_LOCAL_TOKEN")

    def auth(authorization: str | None = Header(default=None)) -> None:
        if token and authorization != f"Bearer {token}":
            raise HTTPException(status_code=401, detail="invalid or missing local token")

    profiles = list(rt.cfg.policy.profiles)

    @app.get("/v1/models", dependencies=[Depends(auth)])
    def models() -> dict:
        return {"object": "list", "data": [
            {"id": p, "object": "model", "created": 0, "owned_by": "cascade"} for p in profiles]}

    @app.post("/v1/chat/completions", dependencies=[Depends(auth)])
    def chat(req: ChatRequest):
        if req.model not in profiles:
            raise HTTPException(status_code=404, detail=f"unknown model '{req.model}'")
        ext = req.cascade or CascadeExt()
        check_epsilon(rt, req.model, ext.epsilon)
        task = TaskRequest(
            query_id=new_id("q"), session_id=ext.session_id, profile=req.model, source="openai_api",
            messages=[Message(role="system" if m.role == "developer" else m.role,
                              content=m.text()) for m in req.messages],
            overrides=Overrides(epsilon=ext.epsilon, detailed=ext.detailed,
                                task_hint=ext.task_hint,  # type: ignore[arg-type]
                                depends_on=ext.depends_on),
            meta=req.metadata or {},
        )
        try:
            resp = rt.pipeline.handle(task)
        except CascadeError as e:  # every executor failed (provider outage): clean 503
            raise HTTPException(status_code=503, detail=str(e)[:500]) from None
        created = int(time.time())
        cascade_obj = {
            "assurance": resp.assurance, "certificate": resp.certificate.model_dump(),
            "tier": resp.tier, "executor_id": resp.executor_id, "escalations": resp.escalations,
            "cost_usd": resp.cost_usd, "cost_terms": resp.cost_terms, "trace_id": resp.trace_id,
            "answer_certificate": resp.answer_certificate,
        }
        usage = {"prompt_tokens": resp.tokens_in, "completion_tokens": resp.tokens_out,
                 "total_tokens": resp.tokens_in + resp.tokens_out}
        if not req.stream:
            return {
                "id": f"chatcmpl-{resp.query_id}", "object": "chat.completion",
                "created": created, "model": req.model,
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": resp.text}}],
                "usage": usage, "cascade": cascade_obj,
            }

        def chunks() -> Iterator[str]:
            base = {"id": f"chatcmpl-{resp.query_id}", "object": "chat.completion.chunk",
                    "created": created, "model": req.model}
            words = resp.text.split(" ")
            for i, w in enumerate(words):
                piece = w if i == 0 else " " + w
                delta = {"role": "assistant", "content": piece} if i == 0 else {"content": piece}
                body = {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]}
                yield f"data: {json.dumps(body)}\n\n"
            final = {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                     "usage": usage, "cascade": cascade_obj}
            yield f"data: {json.dumps(final)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(chunks(), media_type="text/event-stream")

    # D-106: answer certificates, revocation list, recall feed
    @app.get("/cascade/v1/answer-key")
    def answer_key() -> dict:
        return {"alg": "Ed25519", "public_key_pem": rt.pipeline.signer.public_pem()}

    @app.get("/cascade/v1/answers/{cert_id}", dependencies=[Depends(auth)])
    def answer_status(cert_id: str) -> dict:
        from certcascade.certificate import answer_cert

        st = answer_cert.status(rt.db, cert_id)
        if st is None:
            raise HTTPException(status_code=404, detail="unknown answer certificate")
        return st

    @app.get("/cascade/v1/revocations", dependencies=[Depends(auth)])
    def revocations(since: str | None = None) -> dict:
        from certcascade.certificate import answer_cert

        return {"revoked": answer_cert.crl(rt.db, since)}

    @app.post("/cascade/v1/recalls/run", dependencies=[Depends(auth)])
    def run_recalls(limit: int = 50) -> dict:
        return {"recalls": rt.pipeline.run_recalls(limit)}

    @app.get("/cascade/v1/health")
    def health() -> dict:
        kinds = {sm.id: rt.cfg.models.providers[sm.provider].kind
                 for _, sm in rt.cfg.models.all_submodels()}
        return {"status": "ok", "version": __version__, "run_id": rt.pipeline.run_id,
                "executors": {k: v.fingerprint() for k, v in rt.pipeline.executors.items()},
                "executor_kinds": kinds}

    @app.get("/cascade/v1/trace/{trace_id}", dependencies=[Depends(auth)])
    def trace(trace_id: str) -> dict:
        evs = rt.trace.events(trace_id)
        if not evs:
            raise HTTPException(status_code=404, detail="unknown trace id")
        return {"trace_id": trace_id, "events": [e.model_dump() for e in evs]}

    @app.get("/cascade/v1/trace/{trace_id}/events", dependencies=[Depends(auth)])
    def trace_sse(trace_id: str):
        # P0: replays stored events as SSE. Live push for the UI arrives in U1.
        evs = rt.trace.events(trace_id)

        def gen() -> Iterator[str]:
            for e in evs:
                yield f"event: {e.type}\ndata: {e.model_dump_json()}\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    @app.get("/cascade/v1/ledger/summary", dependencies=[Depends(auth)])
    def ledger_summary(run_id: str | None = None) -> dict:
        rid = run_id or rt.pipeline.run_id
        if not rid:
            raise HTTPException(status_code=404, detail="no run yet")
        return run_summary(rt.db, rid)

    @app.get("/cascade/v1/certificates", dependencies=[Depends(auth)])
    def certificates() -> dict:
        cells = rt.pipeline.registry.list_cells()
        return {"cells": [c.model_dump() for c in cells]}

    @app.get("/cascade/v1/events", dependencies=[Depends(auth)])
    def events(limit: int = 100) -> dict:
        """N5 timeline: change events and certificate state transitions, newest first."""
        ch = [{"ts": r[0], "kind": r[1], "component": r[2], "cells_revoked": r[3],
               "detail": json.loads(r[4] or "{}")} for r in rt.db.query(
            "SELECT ts, kind, component, cells_revoked, detail FROM change_events "
            "ORDER BY id DESC LIMIT ?", (limit,))]
        hist = [{"ts": r[0], "cell_id": r[1], "epoch": r[2], "from": r[3], "to": r[4],
                 "reason": r[5]} for r in rt.db.query(
            "SELECT ts, cell_id, epoch, old_state, new_state, reason FROM cert_history "
            "ORDER BY id DESC LIMIT ?", (limit,))]
        return {"changes": ch, "history": hist}

    @app.get("/cascade/v1/ledger/overview", dependencies=[Depends(auth)])
    def ledger_overview() -> dict:
        return serving_overview(rt.db)

    @app.get("/cascade/v1/config/models", dependencies=[Depends(auth)])
    def get_models() -> dict:
        from certcascade.config.secrets import key_source

        keys = {p.api_key_env: key_source(p.api_key_env)
                for p in rt.cfg.models.providers.values() if p.api_key_env}
        fps = {}
        for _, sm in rt.cfg.models.all_submodels():
            row = rt.db.query("SELECT ts, fp, method FROM fingerprints WHERE component=? "
                              "ORDER BY rowid DESC LIMIT 1", (sm.id,))
            fps[sm.id] = ({"ts": row[0][0], "fp": row[0][1], "method": row[0][2]} if row
                          else None)
        return {"models": rt.cfg.models.model_dump(), "keys": keys, "fingerprints": fps,
                "editable": rt.config_dir is not None,
                "prices": {k: v.model_dump() for k, v in rt.cfg.prices.models.items()}}

    @app.put("/cascade/v1/config/models", dependencies=[Depends(auth)])
    def put_models(body: dict) -> dict:
        """Validate the whole configuration with the new models section, then write
        models.yaml. Takes effect after a restart (running cells keep their deps)."""
        import yaml

        from certcascade.config.loader import load_config
        from certcascade.config.schema import CascadeConfig, ModelsConfig

        if rt.config_dir is None:
            raise HTTPException(status_code=409, detail="running on bundled templates: run "
                                                        "`cascade init` to get an editable config")
        try:
            models = ModelsConfig(**body)
            current = load_config(rt.config_dir)
            CascadeConfig(**{**current.model_dump(), "models": models.model_dump()})
        except Exception as e:  # noqa: BLE001 - surfaced to the form
            raise HTTPException(status_code=422, detail=str(e)[:800]) from None
        (rt.config_dir / "models.yaml").write_text(
            "# Written by the CASCADE UI (Models & Tiers). Keys are never stored here.\n"
            + yaml.safe_dump(models.model_dump(exclude_none=True), sort_keys=False),
            encoding="utf-8")
        return {"saved": True, "restart_required": True}

    @app.post("/cascade/v1/keys", dependencies=[Depends(auth)])
    def put_key(body: KeyBody) -> dict:
        """Write-only: stores a provider key in the OS keyring (else the gitignored .env).
        The value is never echoed, logged or readable back through any endpoint."""
        from certcascade.config.secrets import set_key

        allowed = {p.api_key_env for p in rt.cfg.models.providers.values() if p.api_key_env}
        if body.name not in allowed:
            raise HTTPException(status_code=422, detail=f"unknown key name; expected one of "
                                                        f"{sorted(allowed)}")
        try:
            where = set_key(body.name, body.value)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from None
        return {"stored": where, "name": body.name}

    @app.get("/cascade/v1/settings", dependencies=[Depends(auth)])
    def settings() -> dict:
        cfg_dir = str(rt.config_dir) if rt.config_dir else None
        cmd = "cascade mcp" + (f' --config-dir "{cfg_dir}"' if cfg_dir else "")
        return {
            "policy": rt.cfg.policy.model_dump(exclude={"flags"}),
            "flags": rt.pipeline.flags.snapshot(),
            "paths": {"config": cfg_dir, "db": rt.cfg.settings.db_path,
                      "runs": rt.cfg.settings.runs_dir,
                      "artifacts": rt.cfg.settings.artifacts_dir},
            "mcp": {"command": cmd,
                    "claude_code": f"claude mcp add cascade -- {cmd}",
                    "json": {"mcpServers": {"cascade": {
                        "command": "cascade",
                        "args": ["mcp"] + (["--config-dir", cfg_dir] if cfg_dir else [])}}}},
            "log_content": rt.cfg.settings.log_content,
        }

    static = Path(__file__).parent / "static"
    if rt.cfg.settings.ui_enabled and (static / "index.html").exists():
        # Mounted last so API routes win; serves the built UI (docs/09 §2).
        app.mount("/", _UIFiles(directory=static, html=True), name="ui")
    return app


class _UIFiles(StaticFiles):
    """The HTML shell is never cached (asset names are content-hashed), so a rebuilt UI
    shows up on the next load instead of a stale bundle."""

    def file_response(self, full_path, stat_result, scope, status_code=200):
        resp = super().file_response(full_path, stat_result, scope, status_code)
        if str(full_path).endswith(".html"):
            resp.headers["Cache-Control"] = "no-cache"
        return resp
