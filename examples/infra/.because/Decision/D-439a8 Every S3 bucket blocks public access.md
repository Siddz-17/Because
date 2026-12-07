---
type: Decision
agent: ""
approval: approved
approved_by: Karthik Mulugu
author: Karthik Mulugu
checks:
  - "present: block_public_acls\\s*=\\s*true in infra/*.tf"
  - "present: restrict_public_buckets\\s*=\\s*true in infra/*.tf"
choice: Each aws_s3_bucket has a public access block with all four settings true.
context: ""
id: D-439a8
kind: constraint
name: D-439a8 Every S3 bucket blocks public access
rationale: A public bucket is the most common cloud data leak; making it structural beats reviewing ACLs.
recorded_at: 2026-12-07T14:21:47+00:00
recorded_commit: c6b3e3f
severity: hard
source: audit 2025-Q4
state: active
title: Every S3 bucket blocks public access
ABOUT:
  - "[[Topic/security]]"
  - "[[Topic/storage]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: 17a5c011ce2d2a30
    symbol: ""
    target: "[[Path/infra/s3.tf]]"
REJECTED:
  - "[[Alternative/D-439a8 alt1 review bucket ACLs case by case]]"
---
