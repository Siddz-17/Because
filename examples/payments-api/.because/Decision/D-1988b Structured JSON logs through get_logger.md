---
type: Decision
agent: ""
author: Claude
checks:
  - "absent: \\bprint\\( in src/**/*.py"
  - "present: def get_logger in src/common/log.py"
choice: All logging goes through src/common/log.get_logger, which writes one JSON object per line.
context: ""
id: D-1988b
kind: convention
name: D-1988b Structured JSON logs through get_logger
rationale: Loki parses JSON lines; ad-hoc prints were unsearchable during INC-88.
recorded_at: 2026-12-06T20:56:10+00:00
recorded_commit: "7317724"
severity: soft
source: incident INC-88 postmortem
state: active
title: Structured JSON logs through get_logger
ABOUT:
  - "[[Topic/observability]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: 0e4c5e1409d1a872
    symbol: get_logger
    target: "[[Path/src/common/log.py]]"
REJECTED:
  - "[[Alternative/D-1988b alt1 print statements for debugging output]]"
  - "[[Alternative/D-1988b alt2 stdlib logging.basicConfig]]"
---
