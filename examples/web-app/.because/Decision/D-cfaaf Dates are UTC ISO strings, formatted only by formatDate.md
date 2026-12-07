---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks:
  - "absent: toLocaleString\\( in src/components/**/*"
  - "present: Intl\\.DateTimeFormat in src/lib/dates.ts"
choice: APIs and state carry ISO 8601 UTC strings; only src/lib/dates.ts turns them into text, with Intl.DateTimeFormat.
context: ""
id: D-cfaaf
kind: convention
name: D-cfaaf Dates are UTC ISO strings, formatted only by formatDate
rationale: Mixed Date objects and local strings caused off-by-one-day bugs for users west of UTC.
recorded_at: 2026-12-07T14:21:47+00:00
recorded_commit: c6b3e3f
severity: hard
source: bug WEB-12
state: active
title: Dates are UTC ISO strings, formatted only by formatDate
ABOUT:
  - "[[Topic/dates]]"
  - "[[Topic/i18n]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 36501893e01549b0
    symbol: ""
    target: "[[Path/src/lib/dates.ts]]"
REJECTED:
  - "[[Alternative/D-cfaaf alt1 moment.js]]"
  - "[[Alternative/D-cfaaf alt2 format dates with toLocaleString in components]]"
---
