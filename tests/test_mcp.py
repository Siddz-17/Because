"""The MCP server, spoken to over real stdio JSON-RPC, the way Claude Code, Cursor, Codex and
Windsurf talk to it."""
import asyncio
import json
import sys

import pytest

from because import model
from helpers import _retry_decision

mcp = pytest.importorskip("mcp")
from mcp import ClientSession  # noqa: E402
from mcp.client.stdio import StdioServerParameters, stdio_client  # noqa: E402


def _call(root, steps):
    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-m", "because", "--root", str(root), "mcp"])
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                out = {}
                for name, args in steps:
                    if name == "list":
                        out["list"] = sorted(t.name for t in (await s.list_tools()).tools)
                        continue
                    res = await s.call_tool(name, args)
                    text = "".join(getattr(c, "text", "") for c in res.content)
                    out[name] = json.loads(text) if text.strip().startswith(("{", "[")) else text
                return out
    return asyncio.run(asyncio.wait_for(go(), 60))


def test_tools_over_stdio(repo):
    did = model.record(repo, _retry_decision())["id"]
    out = _call(repo, [("list", {}), ("why", {"paths": ["src/pay/retry.py"]}),
                       ("check_intent", {"intent": "use a fixed 1 second sleep between retries", "paths": ["src/pay/retry.py"]}),
                       ("check_validity", {"only_problems": False}),
                       ("graph_query", {"cypher": "MATCH (d:Decision) RETURN d.id AS id"})])
    assert {"why", "check_intent", "record_decision", "check_validity", "confirm_decision", "graph_query",
            "search_decisions"} <= set(out["list"])
    assert out["why"]["decisions"][0]["id"] == did
    assert out["check_intent"]["verdict"] == "RECONSIDER"
    assert out["check_validity"]["total_active"] == 1
    assert out["graph_query"]["rows"] == [{"id": did}]


def test_agent_writes_are_proposals_and_errors_are_explicit(repo):
    did = model.record(repo, _retry_decision())["id"]
    out = _call(repo, [
        ("record_decision", {"title": "Drop idempotency keys", "choice": "no keys", "rationale": "simpler",
                             "supersedes": did}),
        ("confirm_decision", {"decision_id": did}),
        ("graph_query", {"cypher": "MATCH (d:Decision) DETACH DELETE d"}),
        ("why", {"paths": ["../../etc/passwd"]}),
    ])
    rec = out["record_decision"]
    assert rec["approval"] == "pending" and rec["supersedes"] is None  # the hard decision stays in force
    assert "a person must confirm" in out["confirm_decision"]["error"]
    assert "read-only" in out["graph_query"]["error"]
    assert "error" in out["why"] or out["why"]["decisions"] == []


def test_missing_vault_is_an_explicit_error(tmp_path):
    out = _call(tmp_path, [("why", {"paths": ["x.py"]})])
    assert "error" in out["why"] and "no decision has been checked" in out["why"]["hint"]
