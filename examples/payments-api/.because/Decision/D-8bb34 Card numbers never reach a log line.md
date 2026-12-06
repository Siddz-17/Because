---
type: Decision
agent: ""
author: Claude
checks:
  - "present: _REDACT in src/common/log.py"
  - "absent: log\\(.*card_number in src/**/*.py"
choice: The logger redacts card_number, cvv and pan; code never passes card data to log calls.
context: ""
id: D-8bb34
kind: constraint
name: D-8bb34 Card numbers never reach a log line
rationale: "PCI DSS scope: a PAN in logs puts the whole log pipeline in audit scope."
recorded_at: 2026-12-06T20:56:10+00:00
recorded_commit: "7317724"
severity: hard
source: security review SEC-12
state: active
title: Card numbers never reach a log line
ABOUT:
  - "[[Topic/pci]]"
  - "[[Topic/security]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: 0e4c5e1409d1a872
    symbol: get_logger
    target: "[[Path/src/common/log.py]]"
DEPENDS_ON:
  - "[[Decision/D-1988b Structured JSON logs through get_logger]]"
REJECTED:
  - "[[Alternative/D-8bb34 alt1 redact in the log pipeline instead of the app]]"
---
