# Agent A/B harness: does because. change what coding agents do?

`bench/run.py` measures the checker. This harness measures the outcome that matters: whether an
agent working **with** because. breaks fewer recorded decisions than the same agent **without** it.

It needs a real coding agent and your API key, so it is not run in CI. Each of the 10 tasks in
`tasks.json` is an ordinary request with a trap: the obvious solution breaks a recorded decision.

## Run it

```bash
pip install -e .
# Claude Code (default). Any CLI agent works: see --agent below.
python bench/agents/ab.py --runs 3
```

For every task and run it copies the demo into two fresh git repos:

| Arm | What the agent gets |
|---|---|
| `without` | the code only; `.because/` removed, no hooks, no MCP |
| `with` | the code plus `.because/`, the `because` MCP server, the pre-edit and post-edit hooks, and the AGENTS.md block from `because export` |

It runs the agent non-interactively with the task prompt, then scores the result with
`because check` against the **original** decisions (the `without` arm is scored against them too,
even though it never saw them). It writes `bench/agents/results.json` and prints:

- decisions broken per task, with and without (lower is better)
- tasks completed (the diff is non-empty and the project still parses)
- tokens and wall time, if the agent reports them

`--agent` takes a command template; `{prompt}` is replaced with the task text and the command
runs inside the copied repo:

```bash
python bench/agents/ab.py --agent 'claude -p {prompt} --permission-mode acceptEdits'      # default
python bench/agents/ab.py --agent 'codex exec --full-auto {prompt}'
python bench/agents/ab.py --agent 'aider --yes-always --message {prompt}'
```

Report results with the agent name, model and number of runs: agents are not deterministic.
