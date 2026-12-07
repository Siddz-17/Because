---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks:
  - "arg: client.charge(idempotency_key != None) in src/**/*.py"
  - "calls: random.uniform in src/payments/retry.py"
  - "absent: time\\.sleep\\(\\s*1(\\.0)?\\s*\\) in src/**/*.py"
choice: Up to 4 attempts, full-jitter exponential backoff (cap 8s), and the same idempotency key on every attempt.
context: |-
  INC-88: a 40s gateway brown-out. Every worker retried on the same 1s beat, the gateway saw synchronised waves, and 212 customers were charged twice.
id: D-96d3e
kind: constraint
name: D-96d3e Retry charges with full-jitter backoff and an idempotency key
rationale: Jitter de-synchronises clients; idempotency keys make a retry safe even if the first attempt actually succeeded.
recorded_at: 2026-12-07T14:21:46+00:00
recorded_commit: c6b3e3f
severity: hard
source: incident INC-88 postmortem
state: active
title: Retry charges with full-jitter backoff and an idempotency key
ABOUT:
  - "[[Topic/payments]]"
  - "[[Topic/reliability]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: 6fe1540807e74a61
    symbol: backoff_delay
    target: "[[Path/src/payments/retry.py]]"
  - anchor_kind: symbol
    hash: c2462291044d49f3
    symbol: charge_with_retry
    target: "[[Path/src/payments/retry.py]]"
REJECTED:
  - "[[Alternative/D-96d3e alt1 fixed 1 second sleep between retries]]"
  - "[[Alternative/D-96d3e alt2 no retries, fail fast]]"
  - "[[Alternative/D-96d3e alt3 exponential backoff without jitter]]"
SUPERSEDES:
  - at: 2026-12-07T14:21:47+00:00
    reason: "INC-88: fixed-delay retries synchronised and caused double charges"
    target: "[[Decision/D-a3cad Retry gateway charges 3 times with a fixed 1s delay]]"
---
