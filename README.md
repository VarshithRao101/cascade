# CASCADE

**Self-healing, risk-certified orchestration for LLMs.**

CASCADE sits in front of many executors: rules, symbolic solvers, retrieval, local open-weight models, and API models. It sends each query to the cheapest executor that can answer it under a **certified error limit ε**, verifies the answer, and escalates when needed. It keeps that certificate valid when models, verifiers, routers, or traffic change: affected parts are revoked and repaired automatically, and quality is never allowed to degrade silently.

> Status: planning complete, no code yet. This repository is **private**. Do not publish it before IP review (see docs/17).

## Interfaces (planned)
- `pip install certcascade` (name chosen 2026-10-02, D-019), which provides the `cascade` CLI
- An OpenAI-compatible endpoint: `POST /v1/chat/completions` with `model="cascade"`
- An MCP server: `cascade mcp`, for Claude Code, Antigravity, and other MCP clients
- A local chat UI with live route tracing: `cascade serve` and then `http://127.0.0.1:8787`

## Documentation
Start with [CLAUDE.md](CLAUDE.md), then [docs/00_INDEX.md](docs/00_INDEX.md).
