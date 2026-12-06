---
type: Decision
agent: ""
author: Claude
checks:
  - "absent: localStorage\\. in src/components/**/*"
  - "absent: localStorage\\. in src/state/**/*"
  - "present: localStorage in src/lib/storage.ts"
choice: Components and state read and write through load() and save() in src/lib/storage.ts, which catch failures and version keys.
context: Safari private mode throws on localStorage writes; a crash on checkout came from a component writing directly.
id: D-d1e08
kind: constraint
name: D-d1e08 Only lib-storage.ts touches localStorage
rationale: One place to handle unavailable storage and to migrate key shapes between releases.
recorded_at: 2026-12-06T20:10:58+00:00
recorded_commit: e72a867
severity: hard
source: incident WEB-31
state: active
title: Only lib/storage.ts touches localStorage
ABOUT:
  - "[[Topic/reliability]]"
  - "[[Topic/storage]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 36c1b01fafa3e94e
    symbol: ""
    target: "[[Path/src/lib/storage.ts]]"
REJECTED:
  - "[[Alternative/D-d1e08 alt1 read and write localStorage directly in components]]"
  - "[[Alternative/D-d1e08 alt2 IndexedDB for everything]]"
---
