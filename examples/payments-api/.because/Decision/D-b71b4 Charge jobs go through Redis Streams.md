---
type: Decision
agent: ""
author: Claude
checks:
  - "present: xadd in src/worker/queue.py"
  - "absent: (?i)kafka in src/**/*.py"
choice: A Redis Stream with a consumer group feeds the charge worker.
context: ""
id: D-b71b4
kind: decision
name: D-b71b4 Charge jobs go through Redis Streams
rationale: We already run Redis; streams give at-least-once delivery with consumer groups, which idempotency keys make safe.
recorded_at: 2026-12-06T20:56:10+00:00
recorded_commit: "7317724"
severity: soft
source: "PR #57"
state: active
title: Charge jobs go through Redis Streams
ABOUT:
  - "[[Topic/infrastructure]]"
  - "[[Topic/payments]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 1db0a1c9dd6c368e
    symbol: ""
    target: "[[Path/src/worker/queue.py]]"
DEPENDS_ON:
  - |-
    [[Decision/D-96d3e Retry charges with full-jitter backoff and an idempotency key]]
REJECTED:
  - "[[Alternative/D-b71b4 alt1 Kafka]]"
  - "[[Alternative/D-b71b4 alt2 Amazon SQS]]"
---
