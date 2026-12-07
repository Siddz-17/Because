---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks: []
choice: On timeout, sleep 1 second and retry, up to 3 times.
context: ""
id: D-a3cad
kind: decision
name: D-a3cad Retry gateway charges 3 times with a fixed 1s delay
rationale: Simple, and good enough for the gateway's occasional blips.
recorded_at: 2026-12-07T14:21:46+00:00
recorded_commit: c6b3e3f
severity: soft
source: initial implementation
state: superseded
title: Retry gateway charges 3 times with a fixed 1s delay
ABOUT:
  - "[[Topic/payments]]"
  - "[[Topic/reliability]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: c2462291044d49f3
    symbol: charge_with_retry
    target: "[[Path/src/payments/retry.py]]"
---
