---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks:
  - "absent: from ['\\\"](redux|@reduxjs/toolkit)['\\\"] in src/**/*"
  - "present: zustand in src/state/store.ts"
choice: Zustand stores in src/state; no Redux.
context: ""
id: D-2812d
kind: decision
name: D-2812d Global state lives in one Zustand store
rationale: Redux boilerplate slowed a four-person team; Zustand gives the same selectors in a fraction of the code.
recorded_at: 2026-12-07T14:21:47+00:00
recorded_commit: c6b3e3f
severity: soft
source: RFC-4
state: active
title: Global state lives in one Zustand store
ABOUT:
  - "[[Topic/state]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: fc43e206c942497c
    symbol: ""
    target: "[[Path/src/state/store.ts]]"
DEPENDS_ON:
  - "[[Decision/D-8a046 All HTTP goes through lib-api.ts]]"
REJECTED:
  - "[[Alternative/D-2812d alt1 Redux Toolkit]]"
  - "[[Alternative/D-2812d alt2 React Context for all global state]]"
SUPERSEDES:
  - at: 2026-12-07T14:21:47+00:00
    reason: Redux boilerplate slowed the team; Zustand covers the same needs
    target: "[[Decision/D-c5607 Redux Toolkit holds global state]]"
---
