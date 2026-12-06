---
type: Decision
agent: ""
author: Claude
checks:
  - "absent: styled-components|@emotion in src/**/*"
  - "absent: styled-components in package.json"
choice: Utility classes with Tailwind; no CSS-in-JS.
context: ""
id: D-abc3b
kind: convention
name: D-abc3b Styling is Tailwind only
rationale: No runtime styling cost and one design vocabulary across the app.
recorded_at: 2026-12-06T20:10:58+00:00
recorded_commit: e72a867
severity: soft
source: design review
state: active
title: Styling is Tailwind only
ABOUT:
  - "[[Topic/styling]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 850f2bddd2b5ba5d
    symbol: ""
    target: "[[Path/tailwind.config.js]]"
DEPENDS_ON:
  - "[[Decision/D-cfaaf Dates are UTC ISO strings, formatted only by formatDate]]"
REJECTED:
  - "[[Alternative/D-abc3b alt1 styled-components]]"
---
