# 2-minute demo video script

Setup: terminal at the repo root with a large font; a browser tab for the report; GitHub or
Obsidian open on `examples/payments-api/.because/`. Run `bash scripts/demo.sh` once beforehand
so you know the timing. Each beat below maps to a step in that script.

| Time | Show | Say |
|---|---|---|
| 0:00-0:12 | README hero image | "Coding agents read your code but not why it's that way. And when they do get context, a study found they follow a stale CLAUDE.md over the real code 90% of the time. Because fixes both." |
| 0:12-0:30 | `.because/Decision/` in GitHub or Obsidian, open the retry decision note | "Decisions live in the repo as Markdown: one note per decision, rejected option and code path. This is Relate's Markdown vault mode, so the same files are a Cypher graph. No server, no API key." |
| 0:30-0:42 | `because check` | "Every decision is anchored to code and carries checks. All nine verified against the code right now." |
| 0:42-0:55 | `because intent "retry with a fixed 1 second sleep"` | "Before coding, the agent asks: has this been tried? Yes, rejected after incident INC-88, and here's why." |
| 0:55-1:10 | hook output (step 3) | "In Claude Code, the first edit to a governed file pauses and the agent gets the why. One time per file, then it gets out of the way." |
| 1:10-1:30 | "simplify retry loop" commit, then `because check`, then the report in the browser | "Someone ships the 'simple' version anyway. Because names the line and the commit. And because it's a graph, the four decisions built on top of it go orange too. CI fails the build." |
| 1:30-1:45 | `because supersede` (step 7), then `because why src/payments/gateway.py` | "Real changes supersede instead of overwrite. The old decision and the reason it was reversed stay in the graph." |
| 1:45-2:00 | commit trailers then `because mine`, and `.mcp.json` | "Capture works from a commit message or the MCP tool, so any agent can record decisions. Because: decision memory your agents can verify." |
