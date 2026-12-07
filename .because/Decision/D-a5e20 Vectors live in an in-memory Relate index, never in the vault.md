---
type: Decision
agent: ""
author: Karthik Mulugu
checks:
  - "present: :memory: in because/context.py"
  - "absent: embedding in because/model.py"
choice: |-
  Embed decisions and rejected alternatives at query time into a :memory: Relate graph with a vector index; discard it after the query.
context: ""
id: D-a5e20
kind: decision
name: D-a5e20 Vectors live in an in-memory Relate index, never in the vault
rationale: Vectors written into notes put hundreds of floats in every file and every diff. They are derived data; the vault holds only what a person should review.
recorded_at: 2026-12-06T20:50:30+00:00
recorded_commit: "7317724"
review_note: |-
  0.3: the in-memory index is reused across requests until the decisions change; still never written to the vault.
reviewed_at: 2026-12-07T14:28:35+00:00
reviewed_commit: c6b3e3f
severity: hard
source: design
state: active
title: Vectors live in an in-memory Relate index, never in the vault
ABOUT:
  - "[[Topic/search]]"
  - "[[Topic/storage]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: 0ca3449cf1661a4d
    symbol: _search
    target: "[[Path/because/context.py]]"
DEPENDS_ON:
  - |-
    [[Decision/D-dfa74 The vault is a Relate directory store with the Markdown codec]]
REJECTED:
  - "[[Alternative/D-a5e20 alt1 store embeddings as properties on Decision notes]]"
---
