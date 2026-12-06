---
type: Decision
agent: ""
author: Claude
checks:
  - "absent: fetch\\( in src/components/**/*"
  - "present: AbortController in src/lib/api.ts"
choice: Components and stores call api(); nothing else calls fetch().
context: ""
id: D-8a046
kind: constraint
name: D-8a046 All HTTP goes through lib-api.ts
rationale: Auth header, an 8s timeout and error shape live in one place instead of being copied into every call.
recorded_at: 2026-12-06T20:56:10+00:00
recorded_commit: "7317724"
severity: hard
source: "PR #18"
state: active
title: All HTTP goes through lib/api.ts
ABOUT:
  - "[[Topic/http]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 8e884ef5746acc21
    symbol: ""
    target: "[[Path/src/lib/api.ts]]"
DEPENDS_ON:
  - "[[Decision/D-d1e08 Only lib-storage.ts touches localStorage]]"
REJECTED:
  - "[[Alternative/D-8a046 alt1 call fetch directly in components]]"
  - "[[Alternative/D-8a046 alt2 axios]]"
---
