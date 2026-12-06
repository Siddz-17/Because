"""MCP server: decision memory for Claude Code, Cursor, Codex, Windsurf...

    because mcp            (stdio)

Every call opens the vault, answers, and closes it, so people can keep editing
notes, running git and using the CLI at the same time.
"""
from __future__ import annotations

try:  # MCP Python SDK 2.x
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from . import context, model
from .vault import find_root, open_vault, rows

mcp = _Server("because", instructions=(
    "Decision memory for this repository. Call `why` with the files you are about to change "
    "before editing them. Call `check_intent` before trying an approach, to learn whether it "
    "was already rejected. When you choose between options, call `record_decision` with what "
    "you rejected and why. Statuses other than VALID mean the decision may be stale: follow "
    "the code and tell the user."))


def _root():
    return find_root()


@mcp.tool()
def why(paths: list[str], budget_tokens: int = 1500) -> dict:
    """Decisions, constraints and rejected alternatives governing these repo-relative paths,
    each re-verified against the current code (VALID / DRIFTED / VIOLATED / ORPHANED / AT_RISK)."""
    return context.for_paths(_root(), paths, budget_tokens)


@mcp.tool()
def check_intent(intent: str, paths: list[str] | None = None) -> dict:
    """Before implementing: has a similar approach been rejected before, and which hard
    constraints apply to these paths? Returns verdict CLEAR / CONSTRAINED / RECONSIDER."""
    return context.check_intent(_root(), intent, paths)


@mcp.tool()
def search_decisions(query: str, limit: int = 6) -> dict:
    """Semantic search over all decisions and rejected alternatives (including superseded ones)."""
    return context.search(_root(), query, limit)


@mcp.tool()
def record_decision(title: str, choice: str, rationale: str,
                    rejected: list[dict] | None = None, anchors: list[str] | None = None,
                    checks: list[str] | None = None, topics: list[str] | None = None,
                    kind: str = "decision", severity: str = "soft", context_note: str = "",
                    depends_on: list[str] | None = None, supersedes: str = "",
                    source: str = "agent session") -> dict:
    """Record a decision at the moment you make it.
    rejected: [{"text": "the option", "reason": "why not"}] - always include what you didn't pick.
    anchors: repo paths, optionally with a Python symbol: "src/pay/retry.py#charge".
    checks: machine-verifiable lines, e.g. "absent: print\\( in src/**/*.py",
            "present: idempotency_key in src/payments/*.py", "exists: path", "missing: path".
    kind: decision | constraint | convention. severity: hard | soft.
    supersedes: id of a decision this replaces (the old one is kept, marked superseded)."""
    return model.record(_root(), model.NewDecision(
        title=title, choice=choice, rationale=rationale, context=context_note, kind=kind,
        severity=severity, anchors=anchors or [], checks=checks or [], rejected=rejected or [],
        topics=topics or [], depends_on=depends_on or [], source=source, agent="mcp-agent"),
        supersedes=supersedes, supersede_reason=rationale if supersedes else "")


@mcp.tool()
def check_validity(only_problems: bool = True) -> dict:
    """Re-verify every active decision against the working tree."""
    root = _root()
    with open_vault(root, read_only=True) as conn:
        judged = model.validity(root, conn)
    items = [{"id": d["id"], "title": d["title"], "status": d["status"], "reasons": d["reasons"]}
             for d in judged if not only_problems or d["status"] != "VALID"]
    return {"total_active": len(judged), "decisions": items}


@mcp.tool()
def confirm_decision(decision_id: str, note: str = "") -> dict:
    """After re-reading drifted code: the decision still holds. Re-baselines its anchors."""
    return model.confirm(_root(), decision_id, note)


@mcp.tool()
def graph_query(cypher: str, limit: int = 50) -> dict:
    """Read-only Cypher over the decision graph. Labels: Decision, Alternative, Path, Topic.
    Relationships: ANCHORED_TO, REJECTED, SUPERSEDES, DEPENDS_ON, CONFLICTS_WITH, ABOUT."""
    up = cypher.upper()
    if any(w in up for w in ("CREATE", "MERGE", "DELETE", "SET ", "REMOVE", "DROP", "LOAD ")):
        raise ValueError("graph_query is read-only. Use record_decision / confirm_decision to write.")
    with open_vault(_root(), read_only=True) as conn:
        out = rows(conn, cypher)
    return {"rows": out[:limit], "row_count": len(out), "truncated": len(out) > limit}


def serve() -> None:
    mcp.run()


if __name__ == "__main__":
    serve()
