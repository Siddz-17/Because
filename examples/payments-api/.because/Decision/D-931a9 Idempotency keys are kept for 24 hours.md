---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks:
  - "value: KEY_TTL_SECONDS == 86400 in src/payments/idempotency.py"
  - "present: idempotency_keys in src/db/schema.sql"
choice: Store each key with its response in Postgres; a sweeper deletes keys after 24h.
context: ""
id: D-931a9
kind: decision
name: D-931a9 Idempotency keys are kept for 24 hours
rationale: Covers the gateway's 24h retry window without growing the table forever.
recorded_at: 2026-12-07T14:21:47+00:00
recorded_commit: c6b3e3f
severity: soft
source: "PR #64"
state: active
title: Idempotency keys are kept for 24 hours
ABOUT:
  - "[[Topic/payments]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: f69ea80a73562b2c
    symbol: ""
    target: "[[Path/src/payments/idempotency.py]]"
DEPENDS_ON:
  - |-
    [[Decision/D-96d3e Retry charges with full-jitter backoff and an idempotency key]]
  - "[[Decision/D-f9cb3 Orders and ledger live in Postgres]]"
REJECTED:
  - "[[Alternative/D-931a9 alt1 keep idempotency keys forever]]"
  - "[[Alternative/D-931a9 alt2 keep keys in Redis with a TTL]]"
---
