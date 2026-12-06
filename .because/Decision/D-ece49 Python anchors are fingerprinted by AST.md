---
type: Decision
agent: ""
author: Claude
checks:
  - "present: ast\\.dump in because/anchors.py"
choice: Hash ast.dump() of the anchored symbol or module; other files use whitespace-normalised text.
context: ""
id: D-ece49
kind: decision
name: D-ece49 Python anchors are fingerprinted by AST
rationale: Comment and formatting edits are not drift; false alarms teach people to ignore the tool.
recorded_at: 2026-12-06T20:50:30+00:00
recorded_commit: "7317724"
review_note: Reviewed after 0.2 changes (post-edit hook, injection screening, docstring-aware fingerprints); rule still holds.
reviewed_at: 2026-12-06T20:56:22+00:00
reviewed_commit: "7317724"
severity: soft
source: design
state: active
title: Python anchors are fingerprinted by AST
ABOUT:
  - "[[Topic/validity]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: b1ee1cc7435b92ed
    symbol: fingerprint
    target: "[[Path/because/anchors.py]]"
REJECTED:
  - "[[Alternative/D-ece49 alt1 hash the raw file text]]"
---
