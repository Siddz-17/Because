---
type: Decision
agent: ""
author: Karthik Mulugu
checks: []
choice: PreToolUse exits 2 with the decisions on the first edit of a governed file, then gets out of the way.
context: ""
id: D-46b56
kind: decision
name: D-46b56 The Claude Code hook pauses only the first edit per file per session
rationale: Agents don't reliably look decisions up on their own, but blocking every edit gets the hook disabled.
recorded_at: 2026-12-06T20:50:30+00:00
recorded_commit: "7317724"
review_note: Reviewed after 0.2 changes (post-edit hook, injection screening, docstring-aware fingerprints); rule still holds.
reviewed_at: 2026-12-06T20:56:22+00:00
reviewed_commit: "7317724"
severity: soft
source: DLD author's report that agents skip decisions
state: active
title: The Claude Code hook pauses only the first edit per file per session
ABOUT:
  - "[[Topic/agents]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: 5b07ad0af3de1f36
    symbol: main
    target: "[[Path/because/hook.py]]"
REJECTED:
  - "[[Alternative/D-46b56 alt1 inform only, never block]]"
  - "[[Alternative/D-46b56 alt2 block every edit to governed files]]"
---
