# Where existing "why-memory" tools fall short

Research notes behind Because's design (December 2026). Where a claim comes from a
vendor's own write-up or a competitor's critique, it says so.

## The core failure: stale context is obeyed

- Xu & Wu, *Stale Instruction Files Override the Code in Coding Agents*, arXiv:2610.30571
  (preprint, Oct 2026). 40 small Python projects in which CLAUDE.md/AGENTS.md disagreed
  with the code. Claude Code and Codex CLI followed the stale file in **90.1%** of choices,
  even though Claude named the mismatch in 79 of 80 runs. One sentence in the user-level file
  ("follow the existing code when docs disagree, and report it") moved code-following choices
  from 4.2% to 91.4%. Summary: https://www.buildmvpfast.com/blog/outdated-claude-md-agents-md-stale-instruction-files-2026
  -> **Because:** every response carries a live validity status and that instruction (decision D-7890b in `.because/`).
- Rules-file rot: prose conventions have no compiler, so nothing breaks when a rule goes stale.
  https://getunblocked.com/blog/rules-file-rot
- Thoughtworks Radar, *agent instruction bloat*: instruction files grow long, contradictory and
  stale. The Radar recommends converting instructions into deterministic checks.
  https://www.thoughtworks.com/radar/techniques/agent-instruction-bloat
  -> **Because:** executable checks per decision; exported block lists only verified hard constraints.
- ADRs: "an ADR written in 2021 ... is actively misleading", and divergence is invisible.
  https://www.javacodegeeks.com/?p=143468

## Tool by tool

| Tool | What it does well | Gap Because targets |
|---|---|---|
| **Unblocked** | Searches PRs, tickets, Slack and docs over MCP and returns a synthesised answer with sources. | Retrieval only: a decision that left no record can't be recovered, and it doesn't check whether what it found still matches the code. https://getunblocked.com/blog/nobody-understands-our-ai-written-code/ |
| **Decispher** | Passive capture from Slack/GitHub/Jira, typed units, contradiction links, a `check_intent` verdict, generated CLAUDE.md. | Builder's own article; reports no evaluation data, and doesn't say how it's deployed. Capture depends on integrated tools seeing the conversation. https://dev.to/ali_abbas_d8086e0f96d8173/your-ai-agent-doesnt-know-why-your-codebase-looks-like-this-thats-the-whole-problem-3kjl |
| **DLD** (Decision-Linked Development) | Append-only markdown decision log, `@decision` annotations, audit for drift. | Pre-v1 Claude Code skills. The author reports agents don't always read decisions. A commenter (who uses a graph DB) argued markdown is noisy for retrieval, and the author agreed it may not scale. Open question from the thread: flagging decisions whose reasoning went stale while the code still works. https://dev.to/jimutt/the-missing-link-between-ai-agents-and-the-code-they-modify-kke |
| **codebase-intel** | Decision journal with code anchors, drift detector, MCP server. | Decision mining is keyword-heuristic; two of the benchmarked microservices surfaced zero decisions. Drift covers deleted files, review dates and changed files, with no semantic checks. https://dev.to/mutharasu_archunan/the-3-things-ai-coding-agents-still-cant-do-and-how-i-fixed-them-406l |
| **CodeRabbit (Agent for Slack)** | Shared "learnings" layer scoped by team; work persists in Slack. | Its own post lists continuous knowledge maintenance and learning from production outcomes as unsolved, and presents most of the SDLC vision as future direction. https://www.coderabbit.ai/blog/your-ai-agent-has-amnesia |
| **mem0 / Graphiti (Zep) / Cognee** | General agent memory; Graphiti keeps invalidated edges with time. | Per a competitor's critique: none models a decision, its rationale and its alternatives as first-class concepts. mem0 overwrites contradicted facts; Cognee has no supersession. Graphiti needs a graph DB, an LLM and an embedding pipeline. https://dev.to/kgaidev/why-mem0-graphiti-and-cognee-dont-quite-solve-shared-decision-memory-for-claude-code-3g7g . Graphiti's own MCP README says not to use the server as a production deployment: https://vectorize.io/articles/graphiti-review |
| **CLAUDE.md / AGENTS.md / .cursorrules** | Always loaded, zero setup. | Stale and bloated; multiple files drift from each other. https://dev.to/yurukusa/keep-agentsmd-and-claudemd-in-sync-5-user-side-fixes-and-where-each-quietly-breaks-35p5 |

## What Because does differently, in one line each

1. **Verifiable**: decisions carry anchors and checks; status is computed live.
2. **Captured at the moment of choice**: MCP tool plus commit trailers; no Slack ingestion.
3. **Rejections are data**: alternatives are nodes; intents are matched against them.
4. **Lives in the repo**: Relate Markdown vault; review, branch and merge with the code; no server.
5. **Scoped**: traversal from the file being edited, cut to a token budget.
6. **Enforced at the right moment**: PreToolUse gate once per file, and a CI check.
7. **Connected**: DEPENDS_ON risk propagation and SUPERSEDES history.
