# 10 — Integrations: API, MCP, Agents, Local Models, Packaging

## 1. Install and run (planned)
```bash
pip install certcascade                     # PyPI name checked free 2026-10-02 (D-019); private until IP review
cascade init                                # writes config/ templates, creates DB
cascade keys set aggregator                 # prompts for the key; stores it in the OS keyring
cascade serve                               # API + UI at http://127.0.0.1:8787
cascade mcp                                 # MCP server over stdio
```

pip extras:

| Extra | Adds |
|---|---|
| `server` | fastapi, uvicorn, sse-starlette |
| `mcp` | official MCP Python SDK |
| `local` | Ollama client; OpenAI-compatible local servers via LiteLLM |
| `retrieval` | chromadb or faiss-cpu, sentence-transformers |
| `solver` | sympy |
| `eval` | datasets, evalplus, pandas, matplotlib |
| `gpu` | pynvml, codecarbon |
| `all` | everything |

The UI ships prebuilt inside the wheel, so no Node.js is needed by users.

## 2. OpenAI-compatible endpoint
- `POST /v1/chat/completions`
  - `model`: `"cascade"`, `"cascade:strict"` (smaller ε), `"cascade:fast"` (larger ε, no live audits), or any profile defined in `policy.yaml`.
  - `messages`, `stream`, `max_tokens`, and `temperature` are accepted. Temperature is a hint only; the policy decides per executor.
  - Extensions:
    - Request: an optional `cascade` object `{epsilon, detailed, session_id, task_hint}`.
    - Response: a `cascade` object `{assurance, certificate:{cell_id, state, epsilon, delta, epoch}, tier, executor_id, escalations, cost_usd, cost_terms, trace_id}`. Standard OpenAI clients ignore unknown fields.
- `GET /v1/models` lists the cascade profiles.
- Auth: a local bearer token (generated at `cascade init`). The server binds to 127.0.0.1 by default.
- Usage from any OpenAI SDK:
```python
from openai import OpenAI
client = OpenAI(base_url="http://127.0.0.1:8787/v1", api_key="<local cascade token>")
r = client.chat.completions.create(model="cascade", messages=[{"role":"user","content":"..."}])
```
- Any tool that accepts a custom OpenAI base URL can use CASCADE as its "model".

## 3. MCP server (for Claude Code, Antigravity, other agents)
Built on the official MCP Python SDK. Transports: stdio (default) and streamable HTTP (optional).

**Tools**
| Tool | Input | Output |
|---|---|---|
| `cascade_ask` | `question`, `session_id?`, `detailed?`, `epsilon?`, `task_hint?` | `answer`, `assurance`, `certificate`, `tier`, `cost_usd`, `trace_id` |
| `cascade_route_preview` | `question` | estimate (score, u, task, L) + planned cell. Nothing is executed, so it is near-free |
| `cascade_certificates` | `filter?` | cell states summary |
| `cascade_explain` | `trace_id` | full route trace in readable form |
| `cascade_ledger_summary` | `run_id?` | cost by term, tokens, latency |

**Resources:** `cascade://certificates`, `cascade://config/models`, `cascade://ledger/latest`.

**Why agents benefit:** the returned **certificate** lets the calling agent decide whether to trust an answer without re-checking it. That makes CASCADE a risk-typed tool, and the demo can show caller-side savings.

**Status 2026-10-03:** built on MCP Python SDK 2.3 (`MCPServer`); verified with the SDK's own client over stdio (`eval/runners/mcp_demo.py`), including from a fresh venv install. The Settings screen shows ready-to-copy snippets with the absolute config path.

**Claude Code connection** (exact syntax to be re-verified against the current Claude Code docs at build time):
```bash
claude mcp add cascade -- cascade mcp
```
**Antigravity / other MCP clients:** add an MCP server entry with command `cascade` and args `["mcp", "--config-dir", "<abs path>"]` (standard `mcpServers` JSON, shown in Settings). The exact Antigravity format still needs verifying on the owner's machine (Q28).

**Proof it works (deliverable for U3):** a scripted demo in which Claude Code calls `cascade_ask` on a mixed set, plus logs showing certified answers, tiers, and costs.

## 4. Model providers
All calls go through **LiteLLM**, so one adapter covers the aggregator API, OpenAI-compatible servers, Ollama, and vLLM.

| Provider kind | How | Notes |
|---|---|---|
| Aggregator (owner's key) | `openai_compatible` with `base_url` from the owner | Model names come from `models.yaml`. Fingerprint probes guard against silent substitution (N5) |
| Ollama | `http://127.0.0.1:11434` | Works on Windows. Good for the laptop (small models) and the lab |
| vLLM | OpenAI-compatible server on the lab Linux box | Best throughput; needed for batched energy measurements |
| llama.cpp server / LM Studio | OpenAI-compatible | Alternatives |

**Laptop dev model suggestion** (RTX 3050, 4 GB): a 1–3B instruct model at 4-bit through Ollama for T1 experiments. Exact model to be chosen at P1 and recorded in [15](15_DECISIONS.md).

**Local tie-break voter (D-089, in use since 2026-10-06):** `qwen2.5:3b` via Ollama on the laptop GPU (`tiebreak:` in models.yaml). Use the Ollama tray app's server: an `ollama serve` started from inside the Claude app's sandbox gets no GPU and runs 100% on CPU (~10x slower).

### 4b. Gemini (planned; template ready)
`config/models.gemini.example.yaml` holds a ready-to-fill Gemini setup: OpenAI-compatible endpoint `https://generativelanguage.googleapis.com/v1beta/openai/`, key from the env var `CASCADE_GEMINI_KEY` (gitignored .env), two different cheap Gemini models as T1 (their agreement is the main check and the tie-break needs such a pair), a Pro model as T3, and the local voter. Model ids and prices are placeholders by design: fill them from `cascade provider gemini` and Google's official pricing page, then dry-run the labels (owner approves the estimate) and recalibrate. A certificate only covers the models it was measured on, so moving to Gemini is an N5 change event (recertify; carry-over reuses equivalent answers).

**"Every request through CASCADE" for an agent such as Antigravity:** an MCP tool is opt-in (the agent decides when to call `cascade_ask`). To route ALL of an agent's model calls through CASCADE, point the agent's model provider at CASCADE's OpenAI-compatible endpoint (`cascade serve`, `model="cascade"`), if the agent allows a custom base URL; CASCADE then picks the Gemini model per question within the certificate. Whether Antigravity allows this is still to verify on the owner's machine (Q28).

## 5. Lab GPU workflow (Stage B)
1. On the lab machine, run `pip install certcascade[local,gpu,eval]`.
2. Start vLLM or Ollama with the chosen open model(s).
3. Point `models.yaml` T1 (and maybe T2) at the local endpoint.
4. Run `cascade fingerprint && cascade recertify`. This is itself an N5 change event: moving from Stage A to Stage B.
5. Run `cascade eval --suite stageB` with NVML sampling on.
6. Copy `runs/` back for analysis.

## 6. CLI (planned)
`cascade init | serve | mcp | ask | keys set|delete | fingerprint | calibrate | recertify | audit | eval | report | ledger | doctor`

`cascade doctor` checks: Python version, GPU/NVML, provider reachability, key presence (without printing it), DB integrity, and fingerprint freshness.
