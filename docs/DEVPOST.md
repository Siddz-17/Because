# Devpost submission text (paste-ready)

**Project name:** Because

**Tagline:** Decision memory your coding agents can verify: every "why" in your codebase becomes a Relate graph that lives in your repo and is re-checked against the code every time an agent asks.

## Inspiration

Coding agents read code perfectly but have no idea why it looks the way it does. They
"simplify" the jittered retry loop an outage taught you to write, re-propose the database you
already rejected, and obey a CLAUDE.md that went stale months ago. A recent preprint found that
agents followed an outdated instruction file over the real code in about 90% of choices. The
existing fixes each cover only part of the problem: retrieval services can't recover decisions
nobody wrote down, general memory layers overwrite the rejected options teams most need, graph
memory needs a server plus an LLM pipeline, and Markdown ADRs rot with no signal.

## What it does

Because stores decisions as a graph: **Decision** nodes anchored to the **code paths and
symbols** they govern, linked to the **Alternatives** they rejected (with reasons), to the
decisions they **supersede** or **depend on**, and to **Topics**.

- `because check` re-verifies every decision against the working tree: AST fingerprints for drift, plus executable checks (`absent: time\.sleep\(1\) in src/**/*.py`). Each decision gets a live status: VALID, DRIFTED, VIOLATED, ORPHANED or AT_RISK. A broken decision flags everything that depends on it, however many hops away.
- `why <file>` (CLI or MCP) returns only the decisions governing the files being edited, ranked and cut to a token budget, with the instruction that fixes the stale-docs problem: if docs and code disagree, follow the code and report it.
- `check_intent` warns before coding: "this was tried in D-96d3e and rejected because it caused a thundering herd in INC-88."
- Decisions are captured when they're made, through an MCP `record_decision` tool or `Decision:` / `Why:` / `Rejected:` commit trailers.
- A Claude Code hook pauses the first edit to a governed file and hands the agent the why. A CI step fails the build when a hard decision breaks.

## How we built it (how it uses Relate)

- **Directory store with Relate's Markdown codec.** Every node is a note: `.because/Decision/D-96d3e Retry charges with full-jitter backoff….md`, with properties and `[[links]]` in frontmatter, and `Path/` notes mirroring the source tree. The same folder is a Cypher graph for agents and readable, reviewable, mergeable Markdown for people. We tested a two-branch git merge. Relate's engine state and generated index notes are gitignored and rebuilt from the notes, so a fresh clone stays `git status`-clean.
- **In-memory Relate graph** with a vector index (filtered with `WHERE x.kind = 'rejected'`) for semantic search over decisions and rejected alternatives. Vectors are derived at query time and never written into the vault.
- Cypher traversals: `DEPENDS_ON*1..6` risk propagation, `STARTS WITH` directory scoping, explicit transactions so a decision and all its edges commit atomically, and read-only connections so the MCP server and CLI can read while a write happens.
- No server, API key or network call. Python, relate-db, and the MCP SDK.

## What connects to what

Decision → ANCHORED_TO → Path (file, symbol or directory) · Decision → REJECTED → Alternative ·
Decision → SUPERSEDES → Decision · Decision → DEPENDS_ON / CONFLICTS_WITH → Decision ·
Decision → ABOUT → Topic

## Challenges

Making a graph database git-friendly. The Markdown vault needed explicit relationship-type
declarations (a `Meta/schema` note) to rebuild from notes alone, and generated files had to
leave version control. Offline embeddings needed tuning so "remove the idempotency key" isn't
mistaken for a previously rejected "fixed 1s sleep". We also had to undo Relate's
(1 + cos) / 2 score normalisation.

## What's next

AST anchors for TypeScript and Go, a PR bot that proposes decisions from agent sessions, and
cross-repo `DEPENDS_ON` edges for API contracts owned by other teams.

## Try it

```
git clone https://github.com/Siddz-17/Because && cd Because && pip install -e . && pytest -q && bash scripts/demo.sh
cd examples/payments-api && because check && because why src/payments/retry.py
python scripts/inspect_store.py       # inspect the store with Relate alone
```

**Built with:** relate-db · Python · Cypher · MCP · Claude Code hooks · vis-network
