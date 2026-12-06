"""Rebuild this repository's own decision vault (.because/ at the repo root).

Because records its own design decisions, anchored to its own source code, with
checks that `because check --ci` runs in CI. Dogfooding, and a second example.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
os.environ["BECAUSE_STABLE_IDS"] = "1"

from because import model, vault  # noqa: E402
from because.model import NewDecision as D  # noqa: E402


def main() -> None:
    shutil.rmtree(REPO / ".because", ignore_errors=True)
    vault.init(REPO)
    rec = lambda d: model.record(REPO, d)["id"]  # noqa: E731

    store = rec(D(
        title="The vault is a Relate directory store with the Markdown codec",
        kind="decision", severity="hard", topics=["storage", "relate"],
        choice="Store decisions in .because/ as a Relate directory store using the markdown "
               "snapshot codec: one note per node, properties and [[links]] in frontmatter.",
        rationale="The same files are a Cypher graph for agents and readable, reviewable, mergeable "
                  "Markdown for people. Decisions change in PRs like code does.",
        rejected=[{"text": "a single-file .rl store", "reason": "binary in git: no review, no merge"},
                  {"text": "a hosted Neo4j or Zep server", "reason": "infrastructure to run and decisions leave the repo"},
                  {"text": "plain Markdown ADRs", "reason": "no relationships to query, no validity, agents skim and drift"}],
        anchors=["because/vault.py#open_vault", "because/vault.py#init"],
        checks=[r"present: _markdown_codec in because/vault.py"],
        source="design"))

    rec(D(
        title="Relate engine state is rebuilt from notes; only notes are committed",
        kind="decision", severity="hard", topics=["storage", "git"],
        choice="Gitignore .because/.relate/; a Meta/schema note declares every relationship type "
               "with a bare link so a fresh clone or a merge rebuilds the graph from notes alone.",
        rationale="manifest.json conflicted on every two-branch merge, and the generated index.md/log.md "
                  "notes changed whenever the vault was opened. With engine state and generated notes "
                  "gitignored, merges only touch real notes and reading a fresh clone leaves git clean.",
        rejected=[{"text": "commit manifest.json and resolve conflicts with a custom merge driver",
                   "reason": "every teammate would need local git config; forgotten setup breaks merges"}],
        anchors=["because/vault.py#REL_TYPES", "because/vault.py#_bootstrap"],
        checks=[r"present: \.relate/ in because/vault.py", r"present: Meta in because/vault.py",
                r"present: ^log\.md$ in because/vault.py"],
        depends_on=[store], source="merge test, see tests/test_because.py::test_rebuild_from_notes_alone"))

    rec(D(
        title="No LLM, API key or network call in the core",
        kind="constraint", severity="hard", topics=["privacy", "adoption"],
        choice="Capture, retrieval, validity and search run locally with deterministic code.",
        rationale="Judges and teams must be able to clone and run it; decisions often contain "
                  "incident and security details that should not leave the machine.",
        rejected=[{"text": "LLM extraction of decisions from Slack and tickets",
                   "reason": "cost, privacy, and hallucinated decisions nobody actually made"}],
        anchors=["because"],
        checks=[r"absent: (?i)import (openai|anthropic|requests|httpx) in because/*.py",
                r"absent: urllib\.request in because/*.py"],
        source="design"))

    rec(D(
        title="Vectors live in an in-memory Relate index, never in the vault",
        kind="decision", severity="hard", topics=["storage", "search"],
        choice="Embed decisions and rejected alternatives at query time into a :memory: Relate "
               "graph with a vector index; discard it after the query.",
        rationale="Vectors written into notes put hundreds of floats in every file and every diff. "
                  "They are derived data; the vault holds only what a person should review.",
        rejected=[{"text": "store embeddings as properties on Decision notes",
                   "reason": "noisy frontmatter and diffs; switching models would rewrite every note"}],
        anchors=["because/context.py#_search"],
        checks=[r"present: :memory: in because/context.py", r"absent: embedding in because/model.py"],
        depends_on=[store], source="design"))

    rec(D(
        title="Validity is computed live and never written back",
        kind="decision", severity="soft", topics=["validity", "git"],
        choice="because check evaluates anchors and checks against the working tree on every call.",
        rationale="If status were stored, every check run would dirty the repo. Every vault diff "
                  "should be a change a reviewer needs to read.",
        rejected=[{"text": "persist status on each decision note", "reason": "noise commits and stale statuses"}],
        anchors=["because/model.py#validity"], source="design"))

    rec(D(
        title="Short random decision ids",
        kind="decision", severity="soft", topics=["git"],
        choice="Ids look like D-3f9a1 (random); BECAUSE_STABLE_IDS=1 derives them from the title for demos.",
        rationale="Two branches recording decisions at the same time must not collide on merge.",
        rejected=[{"text": "sequential ids like D-0007", "reason": "two branches both create D-0007"}],
        anchors=["because/model.py#_next_id"], source="merge test"))

    rec(D(
        title="Python anchors are fingerprinted by AST",
        kind="decision", severity="soft", topics=["validity"],
        choice="Hash ast.dump() of the anchored symbol or module; other files use whitespace-normalised text.",
        rationale="Comment and formatting edits are not drift; false alarms teach people to ignore the tool.",
        rejected=[{"text": "hash the raw file text", "reason": "every reformat looks like drift"}],
        anchors=["because/anchors.py#fingerprint"],
        checks=[r"present: ast\.dump in because/anchors.py"], source="design"))

    rec(D(
        title="Agent context always says: when docs and code disagree, follow the code",
        kind="constraint", severity="hard", topics=["agents", "validity"],
        choice="Every why/check_intent response and the exported AGENTS.md block carry this instruction, "
               "and every decision carries a live status.",
        rationale="Agents followed stale instruction files over the real code in about 90% of choices; "
                  "one sentence flipped that (Xu and Wu, arXiv 2610.30571).",
        rejected=[{"text": "present decisions as unconditional rules",
                   "reason": "a stale rule is obeyed with full confidence"}],
        anchors=["because/context.py#GUIDANCE", "because/export.py#render"],
        checks=[r"present: follow the existing code in because/context.py",
                r"present: follow the code in because/export.py"],
        source="arXiv 2610.30571"))

    rec(D(
        title="The Claude Code hook pauses only the first edit per file per session",
        kind="decision", severity="soft", topics=["agents"],
        choice="PreToolUse exits 2 with the decisions on the first edit of a governed file, then gets out of the way.",
        rationale="Agents don't reliably look decisions up on their own, but blocking every edit gets the hook disabled.",
        rejected=[{"text": "inform only, never block", "reason": "agents skip context they aren't forced to read"},
                  {"text": "block every edit to governed files", "reason": "friction gets the hook turned off"}],
        anchors=["because/hook.py#main"], source="DLD author's report that agents skip decisions"))
    print("seeded", REPO / ".because")


if __name__ == "__main__":
    main()
