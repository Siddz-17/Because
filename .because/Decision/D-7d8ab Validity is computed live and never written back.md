---
type: Decision
agent: ""
author: Karthik Mulugu
checks: []
choice: because check evaluates anchors and checks against the working tree on every call.
context: ""
id: D-7d8ab
kind: decision
name: D-7d8ab Validity is computed live and never written back
rationale: If status were stored, every check run would dirty the repo. Every vault diff should be a change a reviewer needs to read.
recorded_at: 2026-12-06T20:50:30+00:00
recorded_commit: "7317724"
review_note: |-
  0.3: validity now carries evidence and confidence and uses in-process caches keyed by file stat; still never written to the vault.
reviewed_at: 2026-12-07T14:28:35+00:00
reviewed_commit: c6b3e3f
severity: soft
source: design
state: active
title: Validity is computed live and never written back
ABOUT:
  - "[[Topic/git]]"
  - "[[Topic/validity]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: a48fbb5557ea58a8
    symbol: validity
    target: "[[Path/because/model.py]]"
REJECTED:
  - "[[Alternative/D-7d8ab alt1 persist status on each decision note]]"
---
