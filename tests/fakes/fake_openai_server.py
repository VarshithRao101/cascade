"""A tiny OpenAI-compatible server for offline tests of real-provider adapters.

Behavior by the last user message:
  contains "TRUNCATE" (first call)  -> returns half an answer with finish_reason="length"
  is the continuation prompt        -> returns the rest with finish_reason="stop"
  contains "FAIL500"                -> HTTP 500
otherwise echoes "echo: <last user message>".
Records the Authorization header of each request so tests can check key handling.
"""

from __future__ import annotations

import socket
import threading
import time

import uvicorn
from fastapi import FastAPI, Header, HTTPException, Request

FULL = "The full answer is forty-two."


def make_app(seen_auth: list[str]) -> FastAPI:
    app = FastAPI()

    @app.post("/chat/completions")
    @app.post("/v1/chat/completions")
    async def chat(request: Request, authorization: str | None = Header(default=None)):
        seen_auth.append(authorization or "")
        body = await request.json()
        last = body["messages"][-1]["content"]
        if "FAIL500" in last:
            raise HTTPException(status_code=500, detail="boom")
        if "TRUNCATE" in last:
            text, finish = FULL[:14], "length"
        elif last.startswith("Continue exactly where you stopped"):
            text, finish = FULL[14:], "stop"
        else:
            text, finish = f"echo: {last}", "stop"
        return {
            "id": "fake-1", "object": "chat.completion", "created": int(time.time()),
            "model": body["model"] + "-2026-10-01", "system_fingerprint": "fp_fake",
            "choices": [{"index": 0, "finish_reason": finish,
                         "message": {"role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18,
                      "prompt_tokens_details": {"cached_tokens": 3}},
        }

    return app


class FakeServer:
    def __init__(self) -> None:
        self.seen_auth: list[str] = []
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        cfg = uvicorn.Config(make_app(self.seen_auth), host="127.0.0.1", port=self.port,
                             log_level="error")
        self.server = uvicorn.Server(cfg)
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def __enter__(self) -> FakeServer:
        self.thread.start()
        for _ in range(100):
            if self.server.started:
                break
            time.sleep(0.05)
        return self

    def __exit__(self, *exc) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=5)
