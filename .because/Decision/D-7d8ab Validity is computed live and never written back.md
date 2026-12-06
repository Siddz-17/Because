---
type: Decision
agent: ""
author: Claude
checks: []
choice: because check evaluates anchors and checks against the working tree on every call.
context: ""
id: D-7d8ab
kind: decision
name: D-7d8ab Validity is computed live and never written back
rationale: If status were stored, every check run would dirty the repo. Every vault diff should be a change a reviewer needs to read.
recorded_at: 2026-12-06T20:50:30+00:00
recorded_commit: "7317724"
severity: soft
source: design
state: active
title: Validity is computed live and never written back
ABOUT:
  - "[[Topic/git]]"
  - "[[Topic/validity]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: dd540dfc775720ac
    symbol: validity
    target: "[[Path/because/model.py]]"
REJECTED:
  - "[[Alternative/D-7d8ab alt1 persist status on each decision note]]"
---
