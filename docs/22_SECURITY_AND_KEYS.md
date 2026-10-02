# 22 — Security, Keys, Isolation, Privacy

## 1. API keys
- Keys are stored only in the **OS keyring** (Windows Credential Manager via `keyring`) or in environment variables. `.env` is supported for convenience but is gitignored.
- **Claude never reads, prints, or commits `.env` or keys.**
- `.env.example` lists variable names only, e.g. `CASCADE_AGGREGATOR_KEY=`.
- The UI key input is write-only: the backend stores the key and returns only "set" plus its last 4 characters.
- Keys never appear in logs, ledger rows, trace events, error messages, or URLs.
- The local server issues its own bearer token (`cascade init`) for the OpenAI-compatible endpoint and UI. This is separate from provider keys.

## 2. Network exposure
- The server binds to `127.0.0.1` by default. Exposing it on the LAN (e.g. in the lab) requires an explicit flag and the bearer token.
- CORS: only the local UI origin is allowed by default.
- The MCP server uses stdio by default (no network port). Its HTTP transport is opt-in and token-protected.

## 3. Executing model-written code (code verifier, Python solver)
The owner said a sandbox isn't required. The **minimum safe default** (D-009, PROPOSED) is still:
- a separate subprocess with no shell (`subprocess` with an argument list);
- a hard timeout (e.g. 5–10 s) with a kill on overrun;
- a fresh temp working directory, deleted afterwards;
- an environment stripped of keys and secrets (a clean env dict);
- memory/CPU limits via Windows Job Objects (on Windows) or `resource`/`ulimit` (on Linux);
- an import allowlist / AST check for the solver path (no `os`, `subprocess`, `socket`, `ctypes`, …) where feasible;
- never running with admin rights.

**Honest limitation:** on native Windows, blocking network access per process is not trivial without a firewall rule or WSL2/containers. Options:
- (a) WSL2 or Docker if the owner allows;
- (b) run code verification on the lab Linux machine with network namespaces (`unshare -n`) or firejail;
- (c) accept the risk and document it.

Until this is decided (Q17), code-verifier experiments run on curated benchmark tasks only (HumanEval+/MBPP+), not on arbitrary user prompts.

## 4. Privacy
- Prompts, answers, and traces are stored locally (SQLite/JSONL) for the ledger and research. The UI makes this visible, and a setting can disable content logging (keeping costs only).
- Optional redaction of emails, phone numbers, and keys in logs.
- Nothing is sent to any third party except the configured model providers.
- When the UI is used with the owner's aggregator key, every prompt goes to that provider. The onboarding screen says so.

## 5. Supply chain
- Pin dependency versions (lock file). Install only from PyPI/npm official registries.
- Record licenses in [14](14_REUSE_PLAN.md) and `THIRD_PARTY_NOTICES.md`.
- Pulled repos go into `third_party/` or are installed as packages, never copy-pasted without attribution.
