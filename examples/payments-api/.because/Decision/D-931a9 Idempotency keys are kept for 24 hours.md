---
type: Decision
agent: ""
author: Claude
checks:
  - "present: 24 \\* 3600 in src/payments/idempotency.py"
  - "present: idempotency_keys in src/db/schema.sql"
choice: Store each key with its response in Postgres; a sweeper deletes keys after 24h.
context: ""
id: D-931a9
kind: decision
name: D-931a9 Idempotency keys are kept for 24 hours
rationale: Covers the gateway's 24h retry window without growing the table forever.
recorded_at: 2026-12-04T00:00:09+00:00
recorded_commit: ""
severity: soft
source: "PR #64"
state: active
title: Idempotency keys are kept for 24 hours
ABOUT:
  - "[[Topic/payments]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 23762ad69479ac3b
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
