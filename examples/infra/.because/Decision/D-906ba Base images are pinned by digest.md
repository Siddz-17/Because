---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks:
  - "absent: ^FROM\\s+\\S+:latest in **/Dockerfile*"
  - "present: @sha256: in Dockerfile"
choice: Every FROM line names an image by @sha256 digest; Renovate proposes digest bumps as PRs.
context: Twice a rebuilt :latest image changed system libraries under us and broke prod with no code change.
id: D-906ba
kind: constraint
name: D-906ba Base images are pinned by digest
rationale: The same bytes run in CI, staging and prod, and every base-image change is reviewed.
recorded_at: 2026-12-07T14:21:47+00:00
recorded_commit: c6b3e3f
severity: hard
source: incident OPS-7
state: active
title: Base images are pinned by digest
ABOUT:
  - "[[Topic/docker]]"
  - "[[Topic/supply-chain]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: d359eb8393123a2f
    symbol: ""
    target: "[[Path/Dockerfile]]"
REJECTED:
  - "[[Alternative/D-906ba alt1 use the latest tag for base images]]"
  - "[[Alternative/D-906ba alt2 pin by version tag only]]"
---
