---
type: Decision
agent: ""
author: Claude
checks: []
choice: PreToolUse exits 2 with the decisions on the first edit of a governed file, then gets out of the way.
context: ""
id: D-46b56
kind: decision
name: D-46b56 The Claude Code hook pauses only the first edit per file per session
rationale: Agents don't reliably look decisions up on their own, but blocking every edit gets the hook disabled.
recorded_at: 2026-12-04T00:00:09+00:00
recorded_commit: ""
severity: soft
source: DLD author's report that agents skip decisions
state: active
title: The Claude Code hook pauses only the first edit per file per session
ABOUT:
  - "[[Topic/agents]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: 54fe3732fb1920df
    symbol: main
    target: "[[Path/because/hook.py]]"
REJECTED:
  - "[[Alternative/D-46b56 alt1 inform only, never block]]"
  - "[[Alternative/D-46b56 alt2 block every edit to governed files]]"
---
