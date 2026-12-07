---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks:
  - "present: limits: in k8s/*.yaml"
choice: Every container declares requests and limits.
context: ""
id: D-8addc
kind: decision
name: D-8addc Pods set CPU and memory limits
rationale: One leaking pod used to starve its neighbours on the same node.
recorded_at: 2026-12-07T14:21:47+00:00
recorded_commit: c6b3e3f
severity: soft
source: incident OPS-12
state: active
title: Pods set CPU and memory limits
ABOUT:
  - "[[Topic/kubernetes]]"
  - "[[Topic/reliability]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 73b381d549faec1a
    symbol: ""
    target: "[[Path/k8s/deployment.yaml]]"
DEPENDS_ON:
  - "[[Decision/D-906ba Base images are pinned by digest]]"
REJECTED:
  - "[[Alternative/D-8addc alt1 rely on namespace default limits]]"
---
