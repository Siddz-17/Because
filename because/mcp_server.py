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

import functools

from . import context, model, safety
from .vault import VaultBusy, VaultNotFound, find_root, open_vault, rows

mcp = _Server("because", instructions=(
    "Decision memory for this repository. Call `why` with the files you are about to change "
    "before editing them. Call `check_intent` before trying an approach, to learn whether it "
    "was already rejected. When you choose between options, call `record_decision` with what "
    "you rejected and why. Statuses other than VALID mean the decision may be stale: follow "
    "the code and tell the user."))


def _root():
    return find_root()


def _tool(fn):
    """Register a tool whose failures come back as a clear message with a next step, never a
    stack trace, so an agent can't mistake an error for "no decisions here" and carry on."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except VaultNotFound as e:
            return {"error": str(e), "hint": "Start the server from inside the repo, or pass --root / set BECAUSE_ROOT. "
                    "Until then, no decision has been checked: tell the user."}
        except VaultBusy as e:
            return {"error": str(e), "hint": "Retry in a few seconds."}
        except PermissionError as e:
            return {"error": str(e), "hint": "Ask the user to do this themselves."}
        except ValueError as e:
            return {"error": str(e), "hint": "Fix the arguments and call again."}
        except Exception as e:  # noqa: BLE001
            return {"error": f"{type(e).__name__}: {e}", "hint": "Decision checks did not run. Tell the user; "
                    "do not assume the change is safe."}
    return mcp.tool()(wrapper)


@_tool
def why(paths: list[str], budget_tokens: int = 1500) -> dict:
    """Decisions, constraints and rejected alternatives governing these repo-relative paths,
    each re-verified against the current code (VALID / DRIFTED / VIOLATED / ORPHANED / AT_RISK)."""
    return context.for_paths(_root(), paths, budget_tokens)


@_tool
def check_intent(intent: str, paths: list[str] | None = None) -> dict:
    """Before implementing: has a similar approach been rejected before, and which hard
    constraints apply to these paths? Returns verdict CLEAR / CONSTRAINED / RECONSIDER."""
    return context.check_intent(_root(), intent, paths)


@_tool
def search_decisions(query: str, limit: int = 6) -> dict:
    """Semantic search over all decisions and rejected alternatives (including superseded ones)."""
    return context.search(_root(), query, limit)


@_tool
def record_decision(title: str, choice: str, rationale: str,
                    rejected: list[dict] | None = None, anchors: list[str] | None = None,
                    checks: list[str] | None = None, topics: list[str] | None = None,
                    kind: str = "decision", severity: str = "soft", context_note: str = "",
                    depends_on: list[str] | None = None, supersedes: str = "",
                    source: str = "agent session") -> dict:
    """Record a decision at the moment you make it.
    rejected: [{"text": "the option", "reason": "why not"}] - always include what you didn't pick.
    anchors: repo paths, optionally with a Python symbol: "src/pay/retry.py#charge".
    checks: machine-verifiable rules. Prefer code rules, which read the syntax tree:
            "never-calls: print in src/**/*.py", "calls: backoff_delay in src/pay/retry.py",
            "arg: client.charge(idempotency_key != None) in src/**/*.py",
            "value: KEY_TTL_SECONDS == 86400 in src/pay/idempotency.py",
            "config: on.push.branches == [main] in .github/workflows/deploy.yml".
            Text rules: "absent: <regex> in <glob>", "present: ...", "exists: path", "missing: path".
    Decisions you record are proposals until a person approves them (`because approve <id>`).
    kind: decision | constraint | convention. severity: hard | soft.
    supersedes: id of a decision this replaces (the old one is kept, marked superseded)."""
    return model.record(_root(), model.NewDecision(
        title=title, choice=choice, rationale=rationale, context=context_note, kind=kind,
        severity=severity, anchors=anchors or [], checks=checks or [], rejected=rejected or [],
        topics=topics or [], depends_on=depends_on or [], source=source, agent="mcp-agent"),  # pending until a person approves
        supersedes=supersedes, supersede_reason=rationale if supersedes else "")


@_tool
def check_validity(only_problems: bool = True) -> dict:
    """Re-verify every active decision against the working tree."""
    root = _root()
    with open_vault(root, read_only=True) as conn:
        judged = model.validity(root, conn)
    items = [{"id": d["id"], "title": d["title"], "status": d["status"], "reasons": d["reasons"]}
             for d in judged if not only_problems or d["status"] != "VALID"]
    return {"total_active": len(judged), "decisions": items}


@_tool
def confirm_decision(decision_id: str, note: str = "") -> dict:
    """After re-reading drifted code: the decision still holds. Re-baselines its anchors.
    Hard decisions can only be confirmed by a person (`because confirm <id>`)."""
    root = _root()
    with open_vault(root, read_only=True) as conn:
        found = rows(conn, "MATCH (d:Decision {id: $id}) RETURN d.severity AS s", {"id": decision_id})
    if not found:
        raise ValueError(f"unknown decision {decision_id}")
    if found[0]["s"] == "hard":
        raise PermissionError(f"{decision_id} is a hard decision; a person must confirm it with "
                              f"`because confirm {decision_id}` after reading the change")
    return model.confirm(root, decision_id, (note + " (confirmed by an agent)").strip())


@_tool
def graph_query(cypher: str, limit: int = 50) -> dict:
    """Read-only Cypher over the decision graph. Labels: Decision, Alternative, Path, Topic.
    Relationships: ANCHORED_TO, REJECTED, SUPERSEDES, DEPENDS_ON, CONFLICTS_WITH, ABOUT."""
    up = cypher.upper()
    if any(w in up for w in ("CREATE", "MERGE", "DELETE", "SET ", "REMOVE", "DROP", "LOAD ")):
        raise ValueError("graph_query is read-only. Use record_decision / confirm_decision to write.")
    with open_vault(_root(), read_only=True) as conn:
        out = rows(conn, cypher)
    cleaned, reasons = safety.clean(out[:limit])  # note text is repository content: screen it
    res = {"rows": cleaned, "row_count": len(out), "truncated": len(out) > limit}
    if reasons:
        res["safety"] = "Some text was withheld: " + "; ".join(sorted(set(reasons)))
    return res


def serve() -> None:
    mcp.run()


if __name__ == "__main__":
    serve()
