"""Claude Code hooks: read the why before the first write, verify after every write.

PreToolUse (gate):

Agents don't reliably go and look up decisions on their own. So the first time
an agent edits a file that recorded decisions govern (once per session per file),
the edit is paused and the decisions are handed to the agent (exit code 2 sends
stderr to Claude). It re-issues the edit knowing the constraints. Later edits
to that file pass straight through. Files with no decisions are never touched.

PostToolUse (verify): after an edit to a governed file, the decisions that govern it are
re-checked. If the edit broke one (VIOLATED, ORPHANED, or put others AT_RISK), the agent is
told at once, with the failing line, and asked to fix the code or supersede the decision.
Agents can't silently walk past a broken rule.

BECAUSE_HOOK_MODE=gate (default) | inform (never block, just print) | off
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

from . import context, model
from .vault import VaultNotFound, find_root, open_vault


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


def _post_edit(root, rel: str, ctx: dict) -> int:
    broken = [d for d in ctx["decisions"] if d["status"] in ("VIOLATED", "ORPHANED")]
    if not broken:
        return 0
    with open_vault(root, read_only=True) as conn:
        everything = model.validity(root, conn)
    at_risk = [d for d in everything if d["status"] == "AT_RISK"]
    lines = [f"[because] Your edit to {rel} broke {len(broken)} recorded decision(s). "
             "Fix the code, or if the decision itself should change, say so and supersede it "
             "(because supersede <id> ...). Do not leave it broken silently."]
    for d in broken:
        lines.append(f"- {d['id']} [{d['status']}] {d['title']}: {d['choice']}")
        for r in d.get("status_reasons", []):
            lines.append(f"    {r}")
    if at_risk:
        lines.append("Now at risk because they depend on it: " + ", ".join(f"{d['id']} {d['title']}" for d in at_risk))
    print("\n".join(lines), file=sys.stderr)
    return 2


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
    if event.get("hook_event_name") == "PostToolUse":
        return _post_edit(root, rel, ctx)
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
