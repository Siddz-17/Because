---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks:
  - "present: xadd in src/worker/queue.py"
  - "absent: (?i)kafka in src/**/*.py"
choice: A Redis Stream with a consumer group feeds the charge worker.
context: ""
id: D-b71b4
kind: decision
name: D-b71b4 Charge jobs go through Redis Streams
rationale: We already run Redis; streams give at-least-once delivery with consumer groups, which idempotency keys make safe.
recorded_at: 2026-12-07T14:21:47+00:00
recorded_commit: c6b3e3f
severity: soft
source: "PR #57"
state: active
title: Charge jobs go through Redis Streams
ABOUT:
  - "[[Topic/infrastructure]]"
  - "[[Topic/payments]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 6f91cb0f6131faf4
    symbol: ""
    target: "[[Path/src/worker/queue.py]]"
DEPENDS_ON:
  - |-
    [[Decision/D-96d3e Retry charges with full-jitter backoff and an idempotency key]]
REJECTED:
  - "[[Alternative/D-b71b4 alt1 Kafka]]"
  - "[[Alternative/D-b71b4 alt2 Amazon SQS]]"
---
