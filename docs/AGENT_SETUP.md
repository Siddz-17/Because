# Connecting your coding agent

because. talks to agents three ways. Use as many as your agent supports.

| Layer | What it does | Works with |
|---|---|---|
| **MCP server** (`because mcp`) | Tools the agent calls: `why`, `check_intent`, `search_decisions`, `record_decision`, `check_validity`, `confirm_decision`, `graph_query` | Any MCP client |
| **Hooks** | Pre-edit: the first edit to a governed file is paused and its decisions are handed over. Post-edit: if the edit broke a decision, the agent is told at once | Claude Code |
| **Instructions block** (`because export`) | A short, verified summary written into `AGENTS.md` / `CLAUDE.md` | Every agent that reads those files |
| **Git pre-commit gate** (`because install-hooks`) | Refuses any commit that breaks a hard decision, whoever or whatever wrote it | Every agent and person |
| **CI** (`because check --ci`) | The same gate on every pull request; cannot be skipped locally | Every agent and person |

Decisions an agent records (through MCP, `because draft --record`, or a commit with an
`Agent:` trailer) are **proposals**: they are shown to agents as "proposed, not yet approved" and
cannot replace an existing decision until a person runs `because approve <id>`. Agents cannot
confirm a drifted hard decision over MCP either. `because pending` lists what is waiting.

Install first: `pip install git+https://github.com/Siddz-17/Because` (or `pip install -e .` in a clone), then `because init` in your repo.

The server finds the vault by walking up from its working directory. Clients that start servers outside your repo (global configs) need `--root /path/to/repo` or the `BECAUSE_ROOT` environment variable.

## Claude Code

```bash
claude mcp add because -- because mcp          # or commit the .mcp.json in this repo
```

Hooks: merge [`integrations/claude-code/settings.json`](../integrations/claude-code/settings.json) into `.claude/settings.json`. It registers `because hook` for `PreToolUse` and `PostToolUse` on `Edit|Write|MultiEdit`.

- `BECAUSE_HOOK_MODE=gate` (default): pause the first edit per file per session and hand over the decisions.
- `BECAUSE_HOOK_MODE=inform`: never pause; print the decisions only.
- `BECAUSE_HOOK_MODE=off`: disable both hooks.

Optional skill: copy [`integrations/claude-code/skills/because/`](../integrations/claude-code/skills/because/) to `.claude/skills/`.

## Cursor

`.cursor/mcp.json` in the repo (or `~/.cursor/mcp.json` with `--root`):

```json
{ "mcpServers": { "because": { "command": "because", "args": ["mcp"] } } }
```

Restart Cursor after editing. Run `because export` so the rules block lands in `AGENTS.md`.

## Codex (CLI and IDE extension)

```bash
codex mcp add because -- because --root "$(pwd)" mcp
```

or in `~/.codex/config.toml` (project-scoped `.codex/config.toml` works for trusted projects):

```toml
[mcp_servers.because]
command = "because"
args = ["mcp"]
```

Codex reads `AGENTS.md`, so run `because export` too.

## Windsurf

Windsurf's config is global: `~/.codeium/windsurf/mcp_config.json` (`%USERPROFILE%\.codeium\windsurf\mcp_config.json` on Windows). Point it at your repo:

```json
{ "mcpServers": { "because": { "command": "because", "args": ["--root", "/path/to/repo", "mcp"] } } }
```

Press refresh in the MCP panel after saving.

## Any other agent

- MCP client: the same `command` / `args` as above.
- No MCP: `because export` writes the verified block; `because why <file>` and `because intent "<plan>" <file>` print the same context the tools return, so a shell-capable agent can call them directly.
- CI: [`integrations/github/because-check.yml`](../integrations/github/because-check.yml) fails a pull request that violates a hard decision, whoever wrote it.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `No decision vault at …/.because` | The server started outside your repo. Add `--root /path/to/repo` or set `BECAUSE_ROOT`. |
| `storage role` error opening the vault | A tool opened a fresh clone without the Markdown codec. Run any `because` command once (it rebuilds `.relate/` from the notes), or `because doctor`. |
| Tools never show up | Restart the client; check `because mcp` runs in a terminal (it waits silently on stdin). On Cursor + WSL, use the project-level `.cursor/mcp.json`. |
| The hook pauses every edit | It pauses once per file per session; a new session pauses again. Use `BECAUSE_HOOK_MODE=inform` to stop pausing. |
| `database is locked` / writer busy | Relate allows one writer per vault. Wait for the other `because` command to finish; reads are never blocked. |
| Everything shows DRIFTED after an upgrade | Fingerprints changed between versions. Run `because check`; anything still DRIFTED changed for real. Review it, then `because confirm <id>`. |
| A decision shows `[withheld from agent context …]` | `because doctor` found text that reads like instructions to an agent (or hidden characters). Fix the note; agents see it again once doctor is clean. |
| A file was renamed and decisions are ORPHANED | `because migrate` shows the new locations git knows about; `because migrate --apply` re-anchors them. |
