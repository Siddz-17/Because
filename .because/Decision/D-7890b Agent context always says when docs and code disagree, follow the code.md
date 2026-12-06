---
type: Decision
agent: ""
author: Claude
checks:
  - "present: follow the existing code in because/context.py"
  - "present: follow the code in because/export.py"
choice: Every why/check_intent response and the exported AGENTS.md block carry this instruction, and every decision carries a live status.
context: ""
id: D-7890b
kind: constraint
name: D-7890b Agent context always says when docs and code disagree, follow the code
rationale: Agents followed stale instruction files over the real code in about 90% of choices; one sentence flipped that (Xu and Wu, arXiv 2610.30571).
recorded_at: 2026-12-04T00:00:09+00:00
recorded_commit: ""
severity: hard
source: arXiv 2610.30571
state: active
title: "Agent context always says: when docs and code disagree, follow the code"
ABOUT:
  - "[[Topic/agents]]"
  - "[[Topic/validity]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: 82dc79011af6ed72
    symbol: GUIDANCE
    target: "[[Path/because/context.py]]"
  - anchor_kind: symbol
    hash: ef508f1ac779606d
    symbol: render
    target: "[[Path/because/export.py]]"
REJECTED:
  - "[[Alternative/D-7890b alt1 present decisions as unconditional rules]]"
---
