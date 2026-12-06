# Because as a product

**One line:** the decision layer for AI-written software. It keeps the "why" next to the code,
verified, so agents and new engineers stop undoing hard-won lessons.

## Problem

Teams now ship code that nobody wrote by hand. The reasoning lived in an agent session that
closed, so review becomes archaeology, and agents re-introduce bugs that past incidents taught
the team to avoid. Every existing answer is either a static file that rots silently
(CLAUDE.md, ADRs) or a retrieval service that surfaces whatever was written in Slack, without
knowing whether it's still true.

## Wedge

Open-source CLI, MCP server and Claude Code hook. Free, local, zero infrastructure, lives in
the repo. Adoption is one `because init` plus one MCP config line, and the value shows up on
day one: `because check` in CI.

## Why now

- Agent-written code share is rising fast, and "why is it like this?" is the top complaint in
  reviews of AI-written code.
- Rules files are the de facto agent context, and they're known to go stale and be obeyed anyway.
- Embedded graph databases (Relate) make a repo-local, queryable, mergeable graph possible
  without a server.

## Business model (open core)

| Free (OSS) | Team | Enterprise |
|---|---|---|
| CLI, MCP, hook, CI check, report | Org-wide decision search across repos; PR bot that proposes decisions from agent sessions; Slack digest of drifted and violated decisions | SSO, audit log, policy packs (PCI, HIPAA) as hard constraints, cross-repo dependency graph |

## Moat

The graph compounds. Decisions link across repos (`DEPENDS_ON` an API contract owned by
another team), and the history of supersessions and incidents becomes institutional memory
that's hard to rebuild elsewhere. Validity checks turn the vault from documentation into a
test suite for intent.

## Risks and answers

- *"Agents will get this natively."* Platform memory is per vendor and per user. Teams use
  several agents, and the decision record belongs with the code, not inside one vendor.
- *"People won't record decisions."* Capture is a side effect: agents call `record_decision`
  when they choose, and commit trailers cost nothing. The CI check is the forcing function.
