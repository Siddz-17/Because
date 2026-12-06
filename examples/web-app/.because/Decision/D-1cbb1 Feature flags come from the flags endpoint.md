---
type: Decision
agent: ""
author: Claude
checks:
  - "present: export const flags in src/flags.ts"
choice: src/flags.ts holds defaults and loads overrides with api('/flags').
context: ""
id: D-1cbb1
kind: decision
name: D-1cbb1 Feature flags come from the flags endpoint
rationale: Product can flip features without a deploy; defaults keep the app working offline.
recorded_at: 2026-12-06T20:10:58+00:00
recorded_commit: e72a867
severity: soft
source: "PR #22"
state: active
title: Feature flags come from the flags endpoint
ABOUT:
  - "[[Topic/release]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 25d178ca1a22d4ea
    symbol: ""
    target: "[[Path/src/flags.ts]]"
DEPENDS_ON:
  - "[[Decision/D-8a046 All HTTP goes through lib-api.ts]]"
REJECTED:
  - "[[Alternative/D-1cbb1 alt1 build-time environment variables for flags]]"
---
