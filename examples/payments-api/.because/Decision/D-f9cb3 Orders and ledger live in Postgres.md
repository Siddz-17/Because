---
type: Decision
agent: ""
author: Claude
checks:
  - "absent: (?i)mongo in src/**/*.py"
  - "present: JSONB in src/db/schema.sql"
choice: Postgres for orders, ledger entries and idempotency keys.
context: ""
id: D-f9cb3
kind: decision
name: D-f9cb3 Orders and ledger live in Postgres
rationale: Ledger writes need multi-row ACID transactions; the team already runs Postgres.
recorded_at: 2026-12-04T00:00:09+00:00
recorded_commit: ""
severity: hard
source: ADR-0002
state: active
title: Orders and ledger live in Postgres
ABOUT:
  - "[[Topic/data]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: f3bf635fab9dcc24
    symbol: ""
    target: "[[Path/src/db/schema.sql]]"
REJECTED:
  - "[[Alternative/D-f9cb3 alt1 MongoDB document store]]"
  - "[[Alternative/D-f9cb3 alt2 DynamoDB]]"
---
