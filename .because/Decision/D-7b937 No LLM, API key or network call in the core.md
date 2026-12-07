---
type: Decision
agent: ""
author: Karthik Mulugu
checks:
  - "absent: (?i)import (openai|anthropic|requests|httpx) in because/*.py"
  - "absent: urllib\\.request in because/*.py"
choice: Capture, retrieval, validity and search run locally with deterministic code.
context: ""
id: D-7b937
kind: constraint
name: D-7b937 No LLM, API key or network call in the core
rationale: Judges and teams must be able to clone and run it; decisions often contain incident and security details that should not leave the machine.
recorded_at: 2026-12-06T20:50:30+00:00
recorded_commit: "7317724"
severity: hard
source: design
state: active
title: No LLM, API key or network call in the core
ABOUT:
  - "[[Topic/adoption]]"
  - "[[Topic/privacy]]"
ANCHORED_TO:
  - anchor_kind: dir
    hash: ""
    symbol: ""
    target: "[[Path/because]]"
REJECTED:
  - "[[Alternative/D-7b937 alt1 LLM extraction of decisions from Slack and tickets]]"
---
