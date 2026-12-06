---
type: Decision
agent: ""
author: Claude
checks:
  - "present: limits: in k8s/*.yaml"
choice: Every container declares requests and limits.
context: ""
id: D-8addc
kind: decision
name: D-8addc Pods set CPU and memory limits
rationale: One leaking pod used to starve its neighbours on the same node.
recorded_at: 2026-12-06T20:10:58+00:00
recorded_commit: e72a867
severity: soft
source: incident OPS-12
state: active
title: Pods set CPU and memory limits
ABOUT:
  - "[[Topic/kubernetes]]"
  - "[[Topic/reliability]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 869e697a4647b912
    symbol: ""
    target: "[[Path/k8s/deployment.yaml]]"
DEPENDS_ON:
  - "[[Decision/D-906ba Base images are pinned by digest]]"
REJECTED:
  - "[[Alternative/D-8addc alt1 rely on namespace default limits]]"
---
