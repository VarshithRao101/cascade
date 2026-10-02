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
from certcascade.core.ids import new_id
from certcascade.core.types import Message, Overrides, TaskRequest
from certcascade.ledger.report import run_summary
from certcascade.runtime import Runtime


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str


class CascadeExt(BaseModel):
    epsilon: float | None = None
    detailed: bool = False
    session_id: str | None = None
    task_hint: str | None = None


class ChatRequest(BaseModel):
    model: str = "cascade"
    messages: list[ChatMessage] = Field(min_length=1)
    stream: bool = False
    max_tokens: int | None = None
    temperature: float | None = None
    cascade: CascadeExt | None = None
    metadata: dict | None = None  # eval-only hooks (e.g. mock gold answers)


def create_app(rt: Runtime) -> FastAPI:
    app = FastAPI(title="CASCADE", version=__version__)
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
        task = TaskRequest(
            query_id=new_id("q"), session_id=ext.session_id, profile=req.model, source="openai_api",
            messages=[Message(role=m.role, content=m.content) for m in req.messages],
            overrides=Overrides(epsilon=ext.epsilon, detailed=ext.detailed,
                                task_hint=ext.task_hint),  # type: ignore[arg-type]
            meta=req.metadata or {},
        )
        resp = rt.pipeline.handle(task)
        created = int(time.time())
        cascade_obj = {
            "assurance": resp.assurance, "certificate": resp.certificate.model_dump(),
            "tier": resp.tier, "executor_id": resp.executor_id, "escalations": resp.escalations,
            "cost_usd": resp.cost_usd, "cost_terms": resp.cost_terms, "trace_id": resp.trace_id,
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
