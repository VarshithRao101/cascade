"""P7 part 7.1: MCP server tools and resources (in-process and over stdio)."""

import json
import sys

import anyio
import pytest

pytest.importorskip("mcp")

from mcp import Client, StdioServerParameters  # noqa: E402

from certcascade.config.loader import templates_dir  # noqa: E402
from certcascade.runtime import build_runtime  # noqa: E402
from certcascade.server.mcp_server import build_server  # noqa: E402

TOOLS = {"cascade_ask", "cascade_route_preview", "cascade_certificates", "cascade_explain",
         "cascade_ledger_summary"}


def _data(result):
    if getattr(result, "structured_content", None):
        sc = result.structured_content
        return sc.get("result", sc) if isinstance(sc, dict) else sc
    return json.loads(result.content[0].text)


@pytest.fixture
def rt(tmp_path):
    r = build_runtime(templates_dir(), db_path=str(tmp_path / "m.db"),
                      runs_dir=str(tmp_path / "runs"))
    yield r
    r.close()


def test_tools_resources_in_process(rt):
    async def main():
        async with Client(build_server(rt)) as c:
            names = {t.name for t in (await c.list_tools()).tools}
            assert names >= TOOLS
            ans = _data(await c.call_tool("cascade_ask", {"question": "What is 2 plus 3?"}))
            assert ans["answer"] and ans["assurance"] in ("certified", "low")
            assert "certificate" in ans and ans["cost_usd"] >= 0
            rule = _data(await c.call_tool("cascade_ask", {"question": "what is 12*(3+4)?"}))
            assert rule["answer"] == "84" and rule["executor"] == "rules"
            exp = _data(await c.call_tool("cascade_explain", {"trace_id": ans["trace_id"]}))
            assert any("S5 route" in s for s in exp["steps"])
            prev = _data(await c.call_tool("cascade_route_preview",
                                           {"question": "Hello there, how are you?"}))
            assert prev["prefilter"]["action"] in ("pass", "answer")
            certs = _data(await c.call_tool("cascade_certificates", {}))
            assert "counts" in certs
            led = _data(await c.call_tool("cascade_ledger_summary", {}))
            assert "error" not in led
            uris = {str(r.uri) for r in (await c.list_resources()).resources}
            assert {"cascade://certificates", "cascade://config/models",
                    "cascade://ledger/latest"} <= uris
            models = await c.read_resource("cascade://config/models")
            text = models.contents[0].text
            assert "api_key_env" in text or "providers" in text
    anyio.run(main)


def test_stdio_subprocess(tmp_path):
    cfg = tmp_path / "config"
    import shutil

    import yaml

    shutil.copytree(templates_dir(), cfg)
    st = yaml.safe_load((cfg / "settings.yaml").read_text())
    st["db_path"] = str(tmp_path / "s.db")
    st["runs_dir"] = str(tmp_path / "runs")
    (cfg / "settings.yaml").write_text(yaml.safe_dump(st))
    params = StdioServerParameters(command=sys.executable,
                                   args=["-m", "certcascade.cli.main", "mcp", "--config-dir",
                                         str(cfg)])

    async def main():
        async with Client(params) as c:
            names = {t.name for t in (await c.list_tools()).tools}
            assert names >= TOOLS
            r = _data(await c.call_tool("cascade_ask", {"question": "Name a prime number."}))
            assert r["answer"]
    anyio.run(main)
