---
type: Decision
agent: ""
author: Karthik Mulugu
checks:
  - "present: \\.relate/ in because/vault.py"
  - "present: Meta in because/vault.py"
  - "present: ^log\\.md$ in because/vault.py"
choice: Gitignore .because/.relate/; a Meta/schema note declares every relationship type with a bare link so a fresh clone or a merge rebuilds the graph from notes alone.
context: ""
id: D-d7e75
kind: decision
name: D-d7e75 Relate engine state is rebuilt from notes; only notes are committed
rationale: manifest.json conflicted on every two-branch merge, and the generated index.md/log.md notes changed whenever the vault was opened. With engine state and generated notes gitignored, merges only touch real notes and reading a fresh clone leaves git clean.
recorded_at: 2026-12-06T20:50:30+00:00
recorded_commit: "7317724"
severity: hard
source: merge test, see tests/test_because.py::test_rebuild_from_notes_alone
state: active
title: Relate engine state is rebuilt from notes; only notes are committed
ABOUT:
  - "[[Topic/git]]"
  - "[[Topic/storage]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: 2379c6003bd2570e
    symbol: REL_TYPES
    target: "[[Path/because/vault.py]]"
  - anchor_kind: symbol
    hash: b03fc3adeac6d0b6
    symbol: _bootstrap
    target: "[[Path/because/vault.py]]"
DEPENDS_ON:
  - |-
    [[Decision/D-dfa74 The vault is a Relate directory store with the Markdown codec]]
REJECTED:
  - "[[Alternative/D-d7e75 alt1 commit manifest.json and resolve conflicts with a]]"
---
