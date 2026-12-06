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
recorded_at: 2026-12-04T00:00:09+00:00
recorded_commit: ""
severity: soft
source: design
state: active
title: Python anchors are fingerprinted by AST
ABOUT:
  - "[[Topic/validity]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: 1d3d780efe073adb
    symbol: fingerprint
    target: "[[Path/because/anchors.py]]"
REJECTED:
  - "[[Alternative/D-ece49 alt1 hash the raw file text]]"
---
