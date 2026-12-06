"""Claude Code PreToolUse hook: read the why before the first write.

Agents don't reliably go and look up decisions on their own. So the first time
an agent edits a file that recorded decisions govern (once per session per file),
the edit is paused and the decisions are handed to the agent (exit code 2 sends
stderr to Claude). It re-issues the edit knowing the constraints. Later edits
to that file pass straight through. Files with no decisions are never touched.

BECAUSE_HOOK_MODE=gate (default) | inform (never block, just print) | off
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

from . import context
from .vault import VaultNotFound, find_root


def _seen_file(session: str) -> Path:
    return Path(tempfile.gettempdir()) / f"because-hook-{session or 'nosession'}.json"


def _format(ctx: dict) -> str:
    lines = [f"[because] {len(ctx['decisions'])} recorded decision(s) govern {', '.join(ctx['paths'])}. "
             "Read them, then re-issue your edit if it is consistent (or explain why not)."]
    for d in ctx["decisions"]:
        lines.append(f"- {d['id']} [{d['status']}, {d['severity']}] {d['title']}")
        lines.append(f"    choice: {d['choice']}")
        lines.append(f"    why: {d['why']}")
        for r in d.get("rejected", []):
            lines.append(f"    rejected: {r['text']} (because {r['reason']})")
        for c in d.get("checks", []):
            lines.append(f"    enforced by check: {c}")
        for reason in d.get("status_reasons", []):
            lines.append(f"    status: {reason}")
    lines.append(ctx["guidance"])
    return "\n".join(lines)


def main(stdin=None) -> int:
    mode = os.environ.get("BECAUSE_HOOK_MODE", "gate")
    if mode == "off":
        return 0
    try:
        event = json.load(stdin or sys.stdin)
    except json.JSONDecodeError:
        return 0
    ti = event.get("tool_input") or {}
    target = ti.get("file_path") or ti.get("notebook_path")
    if not target:
        return 0
    try:
        root = find_root(event.get("cwd") or os.getcwd())
        rel = os.path.relpath(Path(target).resolve(), root).replace("\\", "/")
        if rel.startswith(".."):
            return 0
        ctx = context.for_paths(root, [rel], budget_tokens=1200)
    except (VaultNotFound, ValueError, OSError):
        return 0
    if not ctx["decisions"]:
        return 0
    message = _format(ctx)
    if mode == "inform":
        print(message)
        return 0
    seen_path = _seen_file(event.get("session_id", ""))
    seen = set(json.loads(seen_path.read_text())) if seen_path.exists() else set()
    if rel in seen:
        return 0
    seen.add(rel)
    seen_path.write_text(json.dumps(sorted(seen)))
    print(message, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
