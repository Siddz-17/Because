---
type: Decision
agent: ""
author: Karthik Mulugu
checks:
  - "present: _markdown_codec in because/vault.py"
choice: |-
  Store decisions in .because/ as a Relate directory store using the markdown snapshot codec: one note per node, properties and [[links]] in frontmatter.
context: ""
id: D-dfa74
kind: decision
name: D-dfa74 The vault is a Relate directory store with the Markdown codec
rationale: The same files are a Cypher graph for agents and readable, reviewable, mergeable Markdown for people. Decisions change in PRs like code does.
recorded_at: 2026-12-06T20:50:30+00:00
recorded_commit: "7317724"
review_note: "Reviewed: scoped evaluation and writer lock; the decision still holds."
reviewed_at: 2026-12-06T21:20:21+00:00
reviewed_commit: c6b3e3f
severity: hard
source: design
state: active
title: The vault is a Relate directory store with the Markdown codec
ABOUT:
  - "[[Topic/relate]]"
  - "[[Topic/storage]]"
ANCHORED_TO:
  - anchor_kind: symbol
    hash: a5fabed346b35cbf
    symbol: open_vault
    target: "[[Path/because/vault.py]]"
  - anchor_kind: symbol
    hash: d141aab29ee27d2d
    symbol: init
    target: "[[Path/because/vault.py]]"
REJECTED:
  - "[[Alternative/D-dfa74 alt1 a single-file .rl store]]"
  - "[[Alternative/D-dfa74 alt2 a hosted Neo4j or Zep server]]"
  - "[[Alternative/D-dfa74 alt3 plain Markdown ADRs]]"
---
