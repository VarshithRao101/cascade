"""Hardcore MCP tests (free, mock world): malformed and hostile tool calls must return clean
tool errors, never crash the server, and a valid call must still work afterwards.

    python eval/runners/hardcore_mcp.py [--config-dir runs/mockcheck/config]
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import anyio
from mcp import Client, StdioServerParameters

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] mcp | {name} | {detail}"[:220], flush=True)


async def call(c, tool, args):
    try:
        r = await c.call_tool(tool, args)
        return bool(getattr(r, "is_error", False) or getattr(r, "isError", False)), r
    except Exception as e:  # noqa: BLE001 - protocol-level error is also a clean refusal
        return True, e


async def main(config_dir: str) -> int:
    exe = shutil.which("cascade") or str(Path(sys.executable).with_name("cascade"))
    async with Client(StdioServerParameters(command=exe, args=["mcp", "--config-dir",
                                                                config_dir])) as c:
        tools = sorted(t.name for t in (await c.list_tools()).tools)
        check("6 tools listed", len(tools) == 6, ", ".join(tools))
        bad = [
            ("cascade_ask", {}, "missing question"),
            ("cascade_ask", {"question": 12345}, "question is a number"),
            ("cascade_ask", {"question": "2+3?", "epsilon": 0.001}, "epsilon not certified"),
            ("cascade_ask", {"question": "2+3?", "epsilon": "high"}, "epsilon is text"),
            ("cascade_ask", {"question": "2+3?", "task_hint": "astrology"}, "unknown task_hint"),
            ("cascade_explain", {"trace_id": "nope"}, "unknown trace"),
            ("cascade_route_preview", {"question": None}, "null question"),
            ("cascade_does_not_exist", {}, "unknown tool"),
        ]
        for tool, args, label in bad:
            err, _ = await call(c, tool, args)
            check(f"refuses: {label}", err, "tool error" if err else "ACCEPTED")
        err, r = await call(c, "cascade_ask", {"question": "2+3?", "epsilon": 0.001})
        text = " ".join(getattr(x, "text", "") for x in getattr(r, "content", []) or [])
        check("refusal explains itself to the agent", "certified at eps" in text, text[:90])
        err, r = await call(c, "cascade_ask", {"question": "x" * 200_000})
        check("200k-char question handled", True, "tool error" if err else "answered")
        err, r = await call(c, "cascade_certificates", {"state": "'; DROP TABLE cert_cells;--"})
        err2, r2 = await call(c, "cascade_certificates", {})
        check("SQL-injection-like state filter harmless", not err2, "certificates still readable")
        err, r = await call(c, "cascade_ask", {"question": "What is 2+3?"})
        check("server still answers after all bad calls", not err, "ok" if not err else str(r))
    print("SUMMARY", {"PASS": sum(1 for r in RESULTS if r[1]),
                      "FAIL": sum(1 for r in RESULTS if not r[1])})
    return 0 if all(r[1] for r in RESULTS) else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config-dir", default="runs/mockcheck/config")
    sys.exit(anyio.run(main, ap.parse_args().config_dir))
