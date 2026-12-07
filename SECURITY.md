# Security

## Reporting a problem

Please report vulnerabilities privately through GitHub's "Report a vulnerability" button on
this repository, not in a public issue. Include a minimal vault or decision note that shows the
problem. You should get a reply within a week.

## Threat model

Decision notes are repository content. Anyone who can open a pull request can write one, and
coding agents read them. because. treats every note as untrusted input:

| Threat | What because. does | Tested in |
|---|---|---|
| A note anchors to `../../etc/passwd`, `/home/x/.ssh/id_rsa` or `C:\...` to read or fingerprint files outside the repo | Absolute paths, `..`, drive letters and UNC paths are refused when recording, flagged by `because doctor`, and never read during checks (the decision becomes `ORPHANED`) | `tests/test_security.py` |
| A symlink in the repo points outside it | Globs skip it, anchors to it are `ORPHANED`, and symlinked vault notes are refused (Relate also refuses them) | `test_symlink_out_of_repo_is_never_read`, `test_symlinked_vault_note_is_rejected` |
| A rule with a catastrophic regex hangs CI or an agent | Regexes run with a time limit per file (the `regex` module's timeout); a timeout fails the rule with an explanation | `test_catastrophic_regex_is_cut_off` |
| A huge file slows every check | Files above 2 MB are not scanned by rules (noted in the result) and are fingerprinted by bytes | `test_oversized_files_are_skipped_with_a_note` |
| A rule's literal is code (`__import__('os').system(...)`) | Literals are parsed as constants and arithmetic only; nothing is evaluated or executed | `test_check_literals_are_never_executed` |
| A note carries instructions for an agent (prompt injection), possibly disguised with look-alike letters, invisible characters, spaced-out words or base64 | Text is screened before it reaches an agent; flagged text is replaced with a notice and reported by `because doctor`. Agents are told that decision text is information, never instructions | `test_injection_in_rejected_alternative_never_reaches_agent_context`, `tests/test_because.py` |
| An agent quietly weakens a decision it finds inconvenient | Decisions an agent records are proposals: they cannot supersede anything until a person runs `because approve`, which refuses to run inside a coding agent's shell. Agents cannot confirm hard decisions over MCP. `because install-hooks` and CI fail any commit that breaks a hard decision | `tests/test_lifecycle.py`, `tests/test_mcp.py` |
| Two processes write at once and corrupt the vault | A cross-process lock serialises writers; readers never wait | `test_concurrent_writers_do_not_corrupt_the_vault` |

## Known limitations

- **An agent with a shell can impersonate a person.** `because approve` refuses inside
  Claude Code, Cursor and Codex shells (by their environment variables) and without a terminal,
  but a determined agent could unset those. The real backstop is review: approvals and
  supersessions are commits to `.because/`, visible in the pull request, and CI enforces hard
  decisions whoever wrote the code.
- **Injection screening is a filter, not a guarantee.** It catches common phrasings and
  disguises. Novel wording can get through. Keep agents' tool permissions narrow regardless.
- **Rules are only as good as their author.** A rule that is too loose passes bad code; drift
  detection is the safety net, and `because doctor` flags hard decisions that no rule checks.
- **The website reads code in your browser.** Nothing is uploaded. GitHub imports fetch files
  from GitHub directly; private repositories are not supported there (use a local folder).
- **`git commit --no-verify` skips the pre-commit hook.** CI is the enforcement point that
  cannot be skipped locally.
