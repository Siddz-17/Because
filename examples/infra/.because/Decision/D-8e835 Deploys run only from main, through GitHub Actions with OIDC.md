---
type: Decision
agent: ""
author: Claude
checks:
  - "present: branches: \\[main\\] in .github/workflows/deploy.yml"
  - "present: id-token: write in .github/workflows/deploy.yml"
  - "absent: AWS_SECRET_ACCESS_KEY in .github/**/*.yml"
choice: The deploy workflow triggers on main only and assumes an AWS role through OIDC; no AWS keys exist anywhere.
context: ""
id: D-8e835
kind: constraint
name: D-8e835 Deploys run only from main, through GitHub Actions with OIDC
rationale: Short-lived credentials cannot leak from CI settings, and deploys are tied to reviewed commits.
recorded_at: 2026-12-06T20:10:58+00:00
recorded_commit: e72a867
severity: hard
source: RFC-11
state: active
title: Deploys run only from main, through GitHub Actions with OIDC
ABOUT:
  - "[[Topic/deploy]]"
  - "[[Topic/security]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 16c302e50eb4c2ed
    symbol: ""
    target: "[[Path/_.github/workflows/deploy.yml]]"
  - anchor_kind: file
    hash: 962a3f66544e9dbb
    symbol: ""
    target: "[[Path/infra/iam.tf]]"
DEPENDS_ON:
  - "[[Decision/D-906ba Base images are pinned by digest]]"
REJECTED:
  - "[[Alternative/D-8e835 alt1 long-lived AWS access keys stored as CI secrets]]"
  - "[[Alternative/D-8e835 alt2 keep the Jenkins server]]"
SUPERSEDES:
  - at: 2026-12-06T20:10:58+00:00
    reason: Jenkins needed a maintainer we no longer had; OIDC removes stored keys
    target: "[[Decision/D-f763e Deploy from the self-hosted Jenkins server]]"
---
