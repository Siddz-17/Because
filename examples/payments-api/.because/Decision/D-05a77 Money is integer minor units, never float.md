---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks:
  - "absent: \\bfloat\\b in src/common/money.py"
  - "absent: float\\( in src/**/*.py"
  - "present: BIGINT in src/db/schema.sql"
choice: Represent every amount as an int number of minor units (cents) plus an ISO currency.
context: Early prototype stored dollars as float; reconciliation was off by cents.
id: D-05a77
kind: constraint
name: D-05a77 Money is integer minor units, never float
rationale: Binary floats cannot represent 0.10 exactly; a ledger must sum to the cent.
recorded_at: 2026-12-07T14:21:46+00:00
recorded_commit: c6b3e3f
severity: hard
source: design review 2026-03
state: active
title: Money is integer minor units, never float
ABOUT:
  - "[[Topic/correctness]]"
  - "[[Topic/money]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: cffe0e8dbb15a4e2
    symbol: Money
    target: "[[Path/src/common/money.py]]"
  - anchor_kind: file
    hash: 0b837622c8c438db
    symbol: ""
    target: "[[Path/src/db/schema.sql]]"
DEPENDS_ON:
  - "[[Decision/D-f9cb3 Orders and ledger live in Postgres]]"
REJECTED:
  - "[[Alternative/D-05a77 alt1 float dollars]]"
  - "[[Alternative/D-05a77 alt2 Decimal everywhere]]"
---
