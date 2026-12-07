---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks:
  - "present: timeout=10 in src/payments/gateway.py"
choice: GatewayClient defaults to timeout=10.0 and connect_timeout=3.0.
context: ""
id: D-4ba64
kind: decision
name: D-4ba64 Gateway timeouts 10s read, 3s connect
rationale: Gateway p99.9 is 7s; 10s avoids cutting off slow successes while bounding worker time.
recorded_at: 2026-12-07T14:21:47+00:00
recorded_commit: c6b3e3f
severity: soft
source: INC-88 follow-up
state: active
title: "Gateway timeouts: 10s read, 3s connect"
ABOUT:
  - "[[Topic/payments]]"
  - "[[Topic/reliability]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: aead4ffbcfe3b64e
    symbol: GatewayClient
    target: "[[Path/src/payments/gateway.py]]"
DEPENDS_ON:
  - |-
    [[Decision/D-96d3e Retry charges with full-jitter backoff and an idempotency key]]
REJECTED:
  - "[[Alternative/D-4ba64 alt1 30 second timeout]]"
---
