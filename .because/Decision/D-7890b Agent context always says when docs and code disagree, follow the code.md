---
type: Decision
agent: ""
author: Karthik Mulugu
checks:
  - "present: follow the existing code in because/context.py"
  - "present: follow the code in because/export.py"
choice: Every why/check_intent response and the exported AGENTS.md block carry this instruction, and every decision carries a live status.
context: ""
id: D-7890b
kind: constraint
name: D-7890b Agent context always says when docs and code disagree, follow the code
rationale: Agents followed stale instruction files over the real code in about 90% of choices; one sentence flipped that (Xu and Wu, arXiv 2610.30571).
recorded_at: 2026-12-06T20:50:30+00:00
recorded_commit: "7317724"
review_note: Reviewed after 0.2 changes (post-edit hook, injection screening, docstring-aware fingerprints); rule still holds.
reviewed_at: 2026-12-06T20:56:22+00:00
reviewed_commit: "7317724"
severity: hard
source: arXiv 2610.30571
state: active
title: "Agent context always says: when docs and code disagree, follow the code"
ABOUT:
  - "[[Topic/agents]]"
  - "[[Topic/validity]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: bc7ae43fedb83ac2
    symbol: GUIDANCE
    target: "[[Path/because/context.py]]"
  - anchor_kind: symbol
    hash: a2fcb22803ebb685
    symbol: render
    target: "[[Path/because/export.py]]"
REJECTED:
  - "[[Alternative/D-7890b alt1 present decisions as unconditional rules]]"
---
