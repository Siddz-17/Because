---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks:
  - "missing: .env"
  - "absent: (?i)password\\s*[:=]\\s*\\S+ in k8s/*.yaml"
choice: Pods load secrets through a secretRef synced from Secrets Manager; nothing secret is committed.
context: ""
id: D-2e02f
kind: constraint
name: D-2e02f Secrets come from AWS Secrets Manager
rationale: Rotation happens in one place and no secret ever lands in git history.
recorded_at: 2026-12-07T14:21:47+00:00
recorded_commit: c6b3e3f
severity: hard
source: security review SEC-3
state: active
title: Secrets come from AWS Secrets Manager
ABOUT:
  - "[[Topic/security]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 73b381d549faec1a
    symbol: ""
    target: "[[Path/k8s/deployment.yaml]]"
DEPENDS_ON:
  - |-
    [[Decision/D-8e835 Deploys run only from main, through GitHub Actions with OIDC]]
REJECTED:
  - "[[Alternative/D-2e02f alt1 commit a .env file for local and prod config]]"
  - "[[Alternative/D-2e02f alt2 Kubernetes secrets committed as base64 YAML]]"
---
