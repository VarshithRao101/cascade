"""Scripted MCP demo (U3 deliverable): what Claude Code does after
`claude mcp add cascade -- cascade mcp`. Spawns `cascade mcp` over stdio, lists the tools,
previews and asks a mixed set of questions, then explains the last route and prints the
ledger and certificate summaries.

Usage: python eval/runners/mcp_demo.py [--config-dir DIR]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

import anyio
from mcp import Client, StdioServerParameters

QUESTIONS = ["what is 17*23?", "Name the capital of Japan.",
             "Prove that the square root of 2 is irrational.",
             "What dosage of ibuprofen is safe for a child?", "Hello!"]


def _data(result):
    sc = getattr(result, "structured_content", None)
    if sc:
        return sc.get("result", sc) if isinstance(sc, dict) else sc
    return json.loads(result.content[0].text)


async def main(config_dir: str | None) -> None:
    exe = shutil.which("cascade") or str(Path(sys.executable).with_name("cascade"))
    args = ["mcp"] + (["--config-dir", config_dir] if config_dir else [])
    t0 = time.perf_counter()
    async with Client(StdioServerParameters(command=exe, args=args)) as c:
        tools = sorted(t.name for t in (await c.list_tools()).tools)
        print(f"connected in {time.perf_counter() - t0:.1f}s; tools: {tools}")
        last = None
        for q in QUESTIONS:
            prev = _data(await c.call_tool("cascade_route_preview", {"question": q}))
            r = _data(await c.call_tool("cascade_ask", {"question": q}))
            last = r
            print(f"- {q[:45]:<45} -> {r['answer'][:24]!r:<28} {r['tier']} {r['executor']:<12} "
                  f"{r['assurance']:<9} ${r['cost_usd']:.6f} (preview: {prev.get('executor')})")
        exp = _data(await c.call_tool("cascade_explain", {"trace_id": last["trace_id"]}))
        print("explain (last):", *exp["steps"], sep="\n  ")
        led = _data(await c.call_tool("cascade_ledger_summary", {}))
        print(f"ledger: {led.get('queries')} queries, ${led.get('usd_per_1k', 0):.5f} per 1k")
        print("certificates:", _data(await c.call_tool("cascade_certificates", {}))["counts"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config-dir")
    anyio.run(main, ap.parse_args().config_dir)
