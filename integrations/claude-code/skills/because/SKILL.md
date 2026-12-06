---
name: because
description: Use before changing code in a repo that has a .because/ decision vault, and whenever you choose between implementation options. Looks up why code is the way it is, warns about previously rejected approaches, and records new decisions with their rejected alternatives.
---

# Working with the Because decision vault

This repo records its decisions in `.because/` (a Relate graph stored as Markdown notes).

Before editing files:
1. Run `because why <paths>` (or MCP tool `why`) for the files you will change.
2. If a decision is VALID, keep the change consistent with it.
3. If a decision is DRIFTED, VIOLATED, ORPHANED or AT_RISK, the decision and the code disagree. Follow the existing code, do not "fix" code to match a stale decision, and tell the user.

Before trying an approach, run `because intent "<what you plan>" <paths>`. If the verdict is RECONSIDER, the approach was rejected before: address the recorded reason or pick another approach.

When you choose between options, record the decision:

    because record --title "..." --choice "..." --why "..." \
      --reject "option you didn't pick -- why not" \
      --anchor path/to/file.py#symbol --check 'absent: <regex> in <glob>'

When a decision no longer holds, run `because supersede <id> ...`. Never edit an old decision's rationale.
