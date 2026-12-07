# Because

**Decision memory your coding agents can verify.** Every "why" in your codebase becomes a node in a Relate graph that lives in your repo as plain Markdown, is anchored to the code it governs, and is re-checked against that code every time an agent asks.

![Because report after an agent "simplified" a retry loop](docs/report-violation.png)

*One "simplify retry loop" commit breaks a hard constraint learned in an incident. Because names the line and the commit, and flags the four decisions built on top of it as at risk.*

## Try it in your browser

`site/` is a working web app, not a mock-up: pick one of three demos (Python, TypeScript, infrastructure), **import any public GitHub repo** (or link straight to one with `?repo=owner/name`), or **open a local folder**, and it rebuilds the `.because/` vault as a graph in **Relate's WebAssembly engine**, then runs check, why, intent, record and Cypher queries entirely in the page (no upload, no server). It is a static folder, so any static host serves it: `netlify.toml` in the repo root publishes `site/` on Netlify. Run it locally with `python -m http.server -d site` and open http://localhost:8000. Rebuild its demo data with `python scripts/build_site_demo.py`.

## Use case

AI coding agents can read your code, but they can't see why it looks the way it does. So they "simplify" the jittered retry loop that an outage taught you to write, re-propose the database you already rejected, and confidently follow a `CLAUDE.md` that went stale last quarter.

The tools that exist today each fix part of this and leave a gap (sources in [docs/COMPETITIVE.md](docs/COMPETITIVE.md)):

| What goes wrong today | What Because does |
|---|---|
| **Stale context gets obeyed.** In a recent study, agents followed an outdated CLAUDE.md/AGENTS.md over the real code in 90% of choices. Rules files and ADRs give no signal when they rot. | Each decision is **anchored** to files and symbols (AST-fingerprinted) and carries **executable checks**. Every answer is labelled `VALID`, `DRIFTED`, `VIOLATED`, `ORPHANED` or `AT_RISK`, and comes with the instruction that fixed that study: when docs and code disagree, follow the code and report it. |
| **Retrieval only finds what someone wrote down** (Slack/PR search), or mines it by keyword. | Capture happens **at decision time**: an MCP `record_decision` tool, plus `Decision:` / `Why:` / `Rejected:` commit trailers that any agent or human can write. |
| **Rejected options vanish.** General memory layers overwrite contradicted facts and have no decision model. | Rejected alternatives are **first-class nodes** with reasons. `check_intent` answers "this was tried in D-96d3e and rejected because…". Decisions are append-only; `supersede` keeps the old one and the reason it was reversed. |
| **Infrastructure and privacy cost.** Graph memory needs a database server, an LLM and an embedding pipeline; SaaS tools ingest your Slack. | **Relate embedded in-process. No server, no API key, no network.** The store is a folder of Markdown in your repo, so it clones, branches, merges and gets reviewed in PRs like code. |
| **Instruction bloat**: one ever-growing rules file that agents skim. | **Graph retrieval scoped to the files being edited**, ranked and cut to a token budget. `because export` writes a short, verified block to AGENTS.md/CLAUDE.md instead. |
| **Agents don't reliably look things up.** | A Claude Code **pre-edit gate**: the first edit to a governed file is paused, and the decisions are handed to the agent. A **post-edit check** tells the agent at once if its edit broke a decision. |
| **Memory is an injection channel.** Anything an agent reads as context can carry instructions. | Decision text is **screened** before it reaches an agent: text that reads like instructions to an agent, or hides invisible characters, is withheld and flagged by `because doctor`. Agents are told decisions are information, never commands. |
| **Memory rots silently.** Duplicates, contradictions and dangling links pile up. | `because doctor` lints the vault: broken links, dependency cycles, contradicting checks, near-duplicates, hard rules nothing verifies. `because migrate` follows renames git knows about. |
| **No one sees ripple effects.** | `DEPENDS_ON` edges: when a decision breaks, everything built on it is flagged `AT_RISK`, however many hops away. |

**What connects to what:** decisions → code paths and symbols they govern → alternatives they rejected → decisions they supersede or depend on → topics. The questions that matter are traversals: *which decisions govern this file, directly or through its folder? What breaks if this one is violated? Was this idea already rejected, and why?*

## How it uses Relate

- **Mode: directory store with Relate's Markdown codec** (the decision vault, `.because/`), plus an **in-memory** store for semantic search.
- **Why this mode:** the Markdown codec writes every node as a note, with properties and relationships as frontmatter `[[links]]`:

  ```
  .because/Decision/D-96d3e Retry charges with full-jitter backoff and an idempotency key.md
  .because/Alternative/D-96d3e alt1 fixed 1 second sleep between retries.md
  .because/Path/src/payments/retry.py.md          <- mirrors your source tree
  .because/Topic/payments.md
  ```

  That one choice gives a markdown tool and a graph tool without a trade-off. People read and review decisions on GitHub, browse them in Obsidian, and diff them in PRs. Agents query the same files with Cypher, traversals and vector search through Relate. A single `.rl` file would be binary in git (no review, no merge); a server would mean infrastructure and data leaving the repo. Relate's engine state (`.relate/`) and its generated `index.md`/`log.md` notes are gitignored. A `Meta/schema` note declares every relationship type, so a fresh clone or a two-branch merge rebuilds the graph from the notes alone, and reading a fresh clone leaves `git status` clean (both tested in `tests/test_because.py`).
  Vectors are derived data. They live in a `:memory:` Relate graph built for each query and are never written to the vault, so notes stay clean.
- **What the graph models:**

  ```
  (:Decision)-[:ANCHORED_TO {symbol, hash}]->(:Path)
  (:Decision)-[:REJECTED]->(:Alternative {text, reason})
  (:Decision)-[:SUPERSEDES {reason}]->(:Decision)
  (:Decision)-[:DEPENDS_ON | :CONFLICTS_WITH]->(:Decision)
  (:Decision)-[:ABOUT]->(:Topic)
  ```

  Relate features used: Cypher with variable-length paths (`DEPENDS_ON*1..6` risk propagation), `STARTS WITH` for directory scoping, `MERGE`, explicit transactions (a decision and all its edges commit atomically), a vector index with an index-level filter (`WHERE x.kind = 'rejected'`), and read-only connections, so the MCP server and the CLI can read while a write happens.

## Setup and run

Prerequisites: Python 3.10+ and git.

```bash
git clone https://github.com/Siddz-17/Because && cd Because
pip install -e .                      # installs relate-db and the MCP SDK
pytest -q                             # 100+ tests: security, lifecycle, merges, concurrency, languages, MCP, website
python bench/run.py                   # benchmark: 96 seeded edits, see bench/RESULTS.md
bash scripts/demo.sh                  # the full story on a throwaway copy of the example
```

First result in 10 seconds, on the example project:

```bash
cd examples/payments-api
because check                         # 9/9 decisions verified against the code
because why src/payments/retry.py     # what governs this file, and why
because intent "call the gateway directly from the HTTP handler" src/api/handlers.py
#  -> RECONSIDER: rejected in D-cb22e because gateway p99 of 4s became our p99
because ask "why redis and not kafka"
because report -o report.html         # open in a browser, works offline
```

Use it in your own repo:

```bash
because init                          # creates .because/ ; commit it
because record --title "Money is integer cents" --choice "int minor units" \
  --why "floats can't represent 0.10" --kind constraint --severity hard \
  --anchor src/money.py#Money --check 'absent: float\( in src/**/*.py' \
  --reject "float dollars -- reconciliation drifted by cents"
because check --ci                    # exit 1 if a hard decision is VIOLATED/ORPHANED
because export                        # verified block for AGENTS.md and CLAUDE.md
because doctor                        # lint the vault itself
because impact D-96d3e                # what depends on this decision, and which files it reaches
because history D-96d3e               # what it replaced, what replaced it, who edited the note
because migrate --apply               # re-anchor decisions after files or symbols move
because install-hooks                 # pre-commit gate: no commit may break a hard decision
because draft --from-pr pr.md --from-diff origin/main --record   # proposals from a PR and its diff
because pending && because approve D-1a2b3                       # a person accepts an agent's proposal
```

### Connect your agent

**MCP** (Claude Code, Cursor, Codex, Windsurf…): this repo ships a [`.mcp.json`](.mcp.json) that runs `because mcp`. Tools: `why`, `check_intent`, `search_decisions`, `record_decision`, `check_validity`, `confirm_decision`, `graph_query`. Per-agent setup and troubleshooting: [docs/AGENT_SETUP.md](docs/AGENT_SETUP.md).

**Claude Code hooks:** merge [`integrations/claude-code/settings.json`](integrations/claude-code/settings.json) into `.claude/settings.json` for the pre-edit gate and the post-edit check. Set `BECAUSE_HOOK_MODE=inform` to never block, or `off` to disable.

**CI:** [`integrations/github/because-check.yml`](integrations/github/because-check.yml). This repo runs it on itself.

### Rules

Code rules read the syntax tree, so comments and strings never trip them; text and config rules cover the rest. Examples for every language are in [docs/CHECKS.md](docs/CHECKS.md).

```
never-calls: fetch in src/components/**/*.tsx           calls: random.uniform in src/payments/retry.py
arg: client.charge(idempotency_key != None) in src/**/*.py
value: KEY_TTL_SECONDS == 86400 in src/payments/idempotency.py
config: on.push.branches == [main] in .github/workflows/deploy.yml
absent: <regex> in <glob>      present: <regex> in <glob>      exists: <path>      missing: <path>
```

Anchors are `path`, `path#function`, `path#Class.method`, or a directory (which governs everything under it). Fingerprints are structural, so comment, whitespace and docstring edits don't count as drift: Python through its AST; JavaScript, TypeScript/TSX, Go, Rust and Java through tree-sitter; YAML, Terraform, Dockerfiles, SQL and everything else through comment-stripped text. Use `because confirm <id>` after re-reading drifted code that still holds.

## Benchmark

Two kinds of numbers, kept apart on purpose. **Synthetic** results measure the checker on seeded edits to this repo's own demo projects; they show it does what it claims, not how much it helps agents on unseen code. **Agent** results need real coding agents and your API key (`bench/agents/ab.py`); none are published yet.

**Checker** (`python bench/run.py`, details in [bench/RESULTS.md](bench/RESULTS.md)), 100 seeded edits (46 hand-written, 54 generated):

| | |
|---|---|
| Rule-breaking edits caught, attributed to the right decision | **50/50** |
| False alarms on harmless edits (refactors, renames, new code) | **0/48** |
| Cosmetic edits (comments, formatting, docstrings) reported as drift | 0/41 |
| Real changes no rule covers, flagged as drift for review | 2/2 |
| Rejected approaches recognised by `check_intent`, tuning set | 34/34, with 0 of 42 unrelated plans flagged |
| ...held-out set (never used for tuning) | **9/11**, with 2 of 30 unrelated plans flagged |
| Context per file vs. loading every decision | 398 vs 2,407 tokens (**83% less**) |

**Scale** (`python bench/scale.py 100 1000 10000`, details in [bench/SCALE.md](bench/SCALE.md)):

| Decisions | Full check (warm) | Context for one file | Intent check (warm) |
|---|---|---|---|
| 100 | 27 ms | 18 ms | 20 ms |
| 1,000 | 278 ms | 98 ms | 139 ms |
| 10,000 | 3.3 s | 1.2 s | 1.3 s |

CI reruns the checker benchmark and fails on any missed violation, missed drift or false alarm, and uploads fresh results as a build artifact.

Architecture, status computation and lifecycle diagrams: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Where the data lives

- **`examples/payments-api/.because/`**: Python service. 10 decisions (one superseded after incident INC-88), 16 rejected alternatives, 9 code paths, 10 topics. Rebuild with `python scripts/seed_example.py`.
- **`examples/web-app/.because/`**: TypeScript and React front end. 7 decisions (Redux superseded by Zustand), 10 rejected alternatives.
- **`examples/infra/.because/`**: Terraform, Docker, Kubernetes and GitHub Actions. 6 decisions (Jenkins superseded by OIDC deploys), 8 rejected alternatives. Rebuild both with `python scripts/seed_more_examples.py`.

because. is language-agnostic: anchors are paths and symbols (structural fingerprints for seven languages, comment-stripped text for the rest) and checks are regexes over globs, so the same vault works for any stack.
- **`.because/`** (repo root): Because's own design decisions, anchored to its own source and checked in CI. Rebuild it with `python scripts/seed_self.py`.
- **`docs/report-example.html`**, **`docs/report-self.html`**: generated graph views.

Open either vault folder in Obsidian to browse the graph, or just click through the notes on GitHub.

### Inspect the store with Relate directly (no Because code)

```bash
pip install relate-db
python scripts/inspect_store.py                       # counts, traversals, supersession history
python scripts/inspect_store.py examples/payments-api/.because "MATCH (d:Decision)-[:REJECTED]->(a) RETURN d.title, a.text, a.reason"
```

Only the notes are committed; Relate's engine state is rebuilt on first open. So the **first** open of a fresh clone must be writable and name the codec: the script does this for you. With the Relate CLI, Relate's docs give the flag `relate --database examples/payments-api/.because --snapshot-format markdown "MATCH (n) RETURN labels(n)[0] AS label, count(*)"`. Later opens need no flag. Opening the folder without the codec on that first open fails with a storage-role error, by design.

## Security and trust

Decision notes are repository content, so because. treats them as untrusted: paths cannot leave the repository (no `..`, absolute paths or symlinks out), regexes run with time limits, rule literals are never executed, and text that reads like instructions to an agent is withheld. Decisions an agent records are proposals until a person approves them. Details, tests and known gaps: [SECURITY.md](SECURITY.md).

## Honest limitations

- Rules check structure and values, not meaning. A violation no rule describes shows up as DRIFTED (the code changed, a person should look), not VIOLATED.
- The website runs code rules on comment-stripped text rather than real syntax trees; the CLI and CI use syntax trees.
- `doctor` on 10,000 decisions takes about a minute; checks and context stay within seconds.
- Agent results (does because. reduce violations by real agents?) are not measured yet; the harness is ready.
- Windows and macOS run in CI; day-to-day development and the numbers above are from Linux.
- Symbol anchors are structural for Python, JavaScript, TypeScript/TSX, Go, Rust and Java. Other files are anchored as a whole (text without comments), so any real change in them counts as drift.
- The benchmark runs on this repo's own demo projects, written alongside the checker. It shows the checker does what it claims; the agent A/B harness in `bench/agents/` is the test of whether agents break fewer decisions, and needs your own agent and API key to run.
- The default embeddings are offline feature hashing (no model download). They are fine for matching intents to rejected options in a few hundred decisions. `BECAUSE_EMBEDDER=fastembed` switches to a neural model.
- Relate allows one writer per vault at a time. Because keeps connections short, but two processes writing at the same instant will retry or fail.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [changelog](CHANGELOG.md) (versioning policy included).

## License

MIT. vis-network (inlined in the HTML report) is MIT/Apache-2.0.
