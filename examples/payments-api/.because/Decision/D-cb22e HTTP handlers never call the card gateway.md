---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks:
  - "absent: GatewayClient|\\.charge\\( in src/api/*.py"
choice: Handlers create an idempotency key, enqueue a job and return 202 Accepted.
context: Calling the gateway inline put its 4s p99 into our API latency and tied up workers.
id: D-cb22e
kind: constraint
name: D-cb22e HTTP handlers never call the card gateway
rationale: The API stays fast while the gateway is slow, and retries happen in one place.
recorded_at: 2026-12-07T14:21:47+00:00
recorded_commit: c6b3e3f
severity: hard
source: "PR #61"
state: active
title: HTTP handlers never call the card gateway
ABOUT:
  - "[[Topic/latency]]"
  - "[[Topic/payments]]"
ANCHORED_TO:
  - anchor_kind: dir
    hash: ""
    symbol: ""
    target: "[[Path/src/api]]"
  - anchor_kind: symbol
    hash: e035a5a96c2c7e19
    symbol: handle
    target: "[[Path/src/worker/charge_worker.py]]"
DEPENDS_ON:
  - |-
    [[Decision/D-96d3e Retry charges with full-jitter backoff and an idempotency key]]
  - "[[Decision/D-b71b4 Charge jobs go through Redis Streams]]"
REJECTED:
  - "[[Alternative/D-cb22e alt1 call the gateway synchronously from the request ha]]"
---
