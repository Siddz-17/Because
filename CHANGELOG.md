# Changelog

because. follows [semantic versioning](https://semver.org). Before 1.0, minor versions may
change the vault format or fingerprints; every such change ships with a migration
(`because upgrade --apply`) and older vaults keep verifying in the meantime. The vault format
is the Markdown notes: they will always stay readable without because.

## 0.3.0 (2026-12-07)

**Verification**
- Code rules that read syntax trees: `calls`, `never-calls`, `arg` (call arguments), `value`
  (constants, arithmetic evaluated safely) and `config` (YAML/JSON/TOML keys). Comments and
  strings never match.
- Drift evidence: the changed lines inside the anchored symbol, the commits that changed them,
  and whether a commit named the decision (an intentional change).
- Verification confidence (high / medium / low) on every decision.
- Symbols: overloads (all, or one by signature), duplicate and conditional definitions, nested
  classes, module-qualified names. A file that stops parsing is reported as unverifiable, not deleted.
- Python fingerprints are now identical across Python 3.10 to 3.13.

**Security**
- Paths in anchors and rules cannot leave the repository (no absolute paths, `..`, or symlinks out).
- Regex time limits; large-file limits; rule literals are never executed.
- Injection screening sees through look-alike letters, invisible characters, spacing and base64.
- Agent-recorded decisions are proposals until `because approve`; agents cannot confirm hard
  decisions over MCP. `because install-hooks` adds a pre-commit gate.

**Graph**
- Risk propagation has no hop limit and is cycle-safe. `doctor` finds every dependency cycle
  (Tarjan), decisions superseded twice (branch merges), git conflict markers in notes, and
  contradictions between code, value and config rules. Recording a contradicting decision is refused.
- A cross-process writer lock.
- `because upgrade` re-records fingerprints after a version change, for unchanged code only.

**Performance**
- Asking about one file evaluates only the decisions governing it and what they depend on.
- Fingerprint, parse and embedding caches; the search index is reused across MCP requests.
- Near-duplicate detection uses the vector index instead of comparing every pair.
- Scale benchmark for 100, 1,000 and 10,000 decisions (`bench/scale.py`).

**Agents and tooling**
- `because draft --from-pr / --from-diff` drafts decisions from PR descriptions and dependency
  or base-image changes. `because pending` lists proposals.
- MCP tools return explicit errors with a next step; `--root` is honoured by `because mcp`.
- Tests: 100+ across security, lifecycle, branches and merges, concurrency, languages, MCP over
  stdio, the website in a browser, and the benchmark itself. CI tests Python 3.10 to 3.13 on
  Linux, plus Windows and macOS, and runs lint, security, benchmark and packaging jobs.
- Website: status filters, search, a health summary, what changed between superseded
  decisions, what breaks downstream, graph export (JSON, SVG), onboarding, and the new rules.

## 0.2.0 (2026-12-06)
- Benchmark and agent A/B harness; tree-sitter fingerprints for JavaScript, TypeScript, Go,
  Rust and Java; `doctor`, `impact`, `history`, `migrate`; injection screening; post-edit hook.

## 0.1.0 (2026-12-04)
- First release for the Relate by Neo4j Hackathon.
