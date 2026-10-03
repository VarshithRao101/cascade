# CASCADE

**Self-healing, risk-certified orchestration for LLMs.**

CASCADE sits in front of many executors: rules, symbolic solvers, retrieval, local open-weight models, and API models. It sends each query to the cheapest executor that can answer it under a **certified error limit ε**, verifies the answer, and escalates when needed. It keeps that certificate valid when models, verifiers, routers, or traffic change: affected parts are revoked and repaired automatically, and quality is never allowed to degrade silently.

> Status (2026-10-03): research phases P0-P7 built and tested on mock models and synthetic events; real-model measurements pending. This repository is **private**. Do not publish it before IP review (see docs/17).

## Install
```bash
pip install "certcascade[all]"        # server + UI, API models, estimator, MCP, keyring, eval
pip install "certcascade[server,mcp]" # light: mock models / strong-only routing, API + MCP
```
Extras: `server`, `api`, `estimator` (pulls torch), `mcp`, `keyring`, `eval`, `gpu`, `all`.

## Use
```bash
cascade init                 # writes ./config (models, prices, policy, verifiers)
cascade doctor               # environment, keys (never printed), DB, fingerprints
cascade serve                # http://127.0.0.1:8787 : chat UI + OpenAI-compatible API
cascade mcp                  # MCP server over stdio
claude mcp add cascade -- cascade mcp     # register with Claude Code
```
- OpenAI-compatible endpoint: `POST /v1/chat/completions` with `model="cascade"`
- MCP tools: `cascade_ask`, `cascade_route_preview`, `cascade_certificates`, `cascade_explain`, `cascade_ledger_summary`

## Documentation
Start with [CLAUDE.md](CLAUDE.md), then [docs/00_INDEX.md](docs/00_INDEX.md).
