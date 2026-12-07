---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks:
  - "absent: (?i)mongo in src/**/*.py"
  - "present: JSONB in src/db/schema.sql"
choice: Postgres for orders, ledger entries and idempotency keys.
context: ""
id: D-f9cb3
kind: decision
name: D-f9cb3 Orders and ledger live in Postgres
rationale: Ledger writes need multi-row ACID transactions; the team already runs Postgres.
recorded_at: 2026-12-07T14:21:47+00:00
recorded_commit: c6b3e3f
severity: hard
source: ADR-0002
state: active
title: Orders and ledger live in Postgres
ABOUT:
  - "[[Topic/data]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 0b837622c8c438db
    symbol: ""
    target: "[[Path/src/db/schema.sql]]"
REJECTED:
  - "[[Alternative/D-f9cb3 alt1 MongoDB document store]]"
  - "[[Alternative/D-f9cb3 alt2 DynamoDB]]"
---
