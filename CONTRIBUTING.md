# Contributing

Thanks for helping. because. is small on purpose: a Python package, a static website, and a
benchmark. Changes are welcome as pull requests.

## Set up

```bash
git clone https://github.com/Siddz-17/Because && cd Because
pip install -e . pytest ruff
pytest -q                       # browser tests need: pip install playwright && playwright install chromium
ruff check because bench tests scripts
python bench/run.py --ci        # the checker benchmark must stay at zero failures
```

## What a good change includes

- **A test.** Every bug fix adds a regression test that fails without the fix. Security fixes go
  in `tests/test_security.py`.
- **A benchmark case** if it changes what the checker reports: add it to `bench/cases.py` with
  the expected outcome (`violation`, `drift`, `clean` or `no-violation`). Don't retune the intent
  matcher against the held-out set in `cases.py`; add new held-out examples instead.
- **A decision**, if it is a design choice. This repo records its own decisions in `.because/`:
  `because record ...` or a `Decision:` / `Why:` / `Rejected:` commit trailer. If your change
  makes one of them drift, re-read it and `because confirm <id>`, or supersede it.
- **Docs** for anything a user sees: `README.md`, `docs/CHECKS.md` for rules, `CHANGELOG.md`.

## Where things live

| Path | What |
|---|---|
| `because/model.py` | recording, supersession, approval, live validity |
| `because/anchors.py`, `because/lang.py` | fingerprints (Python AST, tree-sitter) and symbol lookup |
| `because/checks.py` | the rule language |
| `because/paths.py`, `because/safety.py` | repository boundaries, injection screening |
| `because/integrity.py` | doctor, impact, history, migrate, upgrade |
| `because/context.py`, `because/mcp_server.py`, `because/hook.py` | what agents receive |
| `site/` | the website (Relate WebAssembly, no build step) |
| `bench/` | checker benchmark, scale benchmark, agent A/B harness |

## Versioning

See `CHANGELOG.md`. Anything that changes fingerprints or the note format needs a migration
path and a line in the changelog.

## Code of conduct

Be kind, assume good faith, and keep reviews about the code.
