---
type: Decision
agent: ""
author: Claude
checks:
  - "present: block_public_acls\\s*=\\s*true in infra/*.tf"
  - "present: restrict_public_buckets\\s*=\\s*true in infra/*.tf"
choice: Each aws_s3_bucket has a public access block with all four settings true.
context: ""
id: D-439a8
kind: constraint
name: D-439a8 Every S3 bucket blocks public access
rationale: A public bucket is the most common cloud data leak; making it structural beats reviewing ACLs.
recorded_at: 2026-12-06T20:10:58+00:00
recorded_commit: e72a867
severity: hard
source: audit 2025-Q4
state: active
title: Every S3 bucket blocks public access
ABOUT:
  - "[[Topic/security]]"
  - "[[Topic/storage]]"
ANCHORED_TO:
  - anchor_kind: file
    hash: c31d7a6bfddd7bf3
    symbol: ""
    target: "[[Path/infra/s3.tf]]"
REJECTED:
  - "[[Alternative/D-439a8 alt1 review bucket ACLs case by case]]"
---
