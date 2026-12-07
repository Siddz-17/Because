"""because: decision memory your agents can verify.

  because init                         create .because/ in this repo
  because record ...                   record a decision (or --from-json file)
  because why <path>...                decisions governing these paths, verified now
  because intent "<plan>" [paths]      has this been rejected before? which constraints apply?
  because ask "<question>"             semantic search over decisions + rejected alternatives
  because check [--ci]                 verify every decision against the code
  because confirm <id>                 the code drifted but the decision still holds
  because supersede <id> ...           replace a decision, keeping the old one and the reason
  because link <a> depends_on|conflicts_with <b>
  because retire <id> --reason ...
  because mine                         turn Decision:/Why:/Rejected: commit trailers into decisions
  because export                       regenerate the Because block in AGENTS.md / CLAUDE.md
  because report [-o file]             HTML graph view coloured by live validity
  because doctor [--ci]                vault health: cycles, conflicts, duplicates, broken notes
  because impact <id>                  what depends on a decision, and which files that touches
  because history <id>                 supersession chain, reviews and edits of a decision
  because migrate [--apply]            re-anchor decisions whose code was moved or renamed
  because install-hooks                git pre-commit gate for every agent and person
  because draft --from-pr F --from-diff BASE [--record]   draft decisions from a PR or diff
  because approve <id>                 accept a decision an agent proposed
  because pending                      list agent proposals waiting for approval
  because upgrade [--apply]            refresh fingerprints after upgrading because. (code unchanged)
  because query "<cypher>"             read-only Cypher over the vault
  because mcp                          run the MCP server (stdio)
  because hook                         Claude Code PreToolUse hook (reads JSON on stdin)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import capture, context, export, gitops, integrity, model, report
from .vault import VaultNotFound, find_root, init, open_vault, rows

_ICON = {"VALID": "ok ", "DRIFTED": "~  ", "AT_RISK": "!  ", "ORPHANED": "?  ", "VIOLATED": "X  "}


def _print(obj, as_json: bool):
    if as_json:
        print(json.dumps(obj, indent=2, default=str))
        return False
    return True


def _record_args(p):
    p.add_argument("--title", required=False)
    p.add_argument("--choice")
    p.add_argument("--why", dest="rationale")
    p.add_argument("--context", default="")
    p.add_argument("--kind", default="decision", choices=model.KINDS)
    p.add_argument("--severity", default="soft", choices=model.SEVERITIES)
    p.add_argument("--anchor", action="append", default=[], help="path or path#symbol (repeatable)")
    p.add_argument("--check", action="append", default=[], help="a rule, repeatable. Text: 'absent: <regex> in <glob>', 'present: ...', 'exists: <path>', "
                   "'missing: <path>'. Code: 'never-calls: fetch in src/**/*.tsx', 'calls: <name> in <glob>', "
                   "'arg: client.charge(idempotency_key != None) in src/**/*.py', 'value: TTL == 86400 in src/x.py'. "
                   "Config: 'config: on.push.branches == [main] in .github/workflows/deploy.yml'. See docs/CHECKS.md.")
    p.add_argument("--reject", action="append", default=[],
                   help="'option -- reason' (repeatable)")
    p.add_argument("--topic", action="append", default=[])
    p.add_argument("--depends-on", action="append", default=[])
    p.add_argument("--source", default="")
    p.add_argument("--from-json", help="read all fields from a JSON file")


def _new_decision(a) -> model.NewDecision:
    if a.from_json:
        data = json.loads(Path(a.from_json).read_text())
        data.setdefault("rejected", [])
        return model.NewDecision(**{k: v for k, v in data.items()
                                    if k in model.NewDecision.__dataclass_fields__})
    rejected = []
    for r in a.reject:
        text, _, reason = r.partition("--")
        rejected.append({"text": text.strip(), "reason": reason.strip()})
    return model.NewDecision(title=a.title or "", choice=a.choice or "", rationale=a.rationale or "",
                             context=a.context, kind=a.kind, severity=a.severity, anchors=a.anchor,
                             checks=a.check, rejected=rejected, topics=a.topic,
                             depends_on=a.depends_on, source=a.source)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="because", description="Decision memory your agents can verify.")
    ap.add_argument("--root", help="repo root (default: nearest folder with .because/ or .git/)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    _record_args(sub.add_parser("record"))
    p = sub.add_parser("why"); p.add_argument("paths", nargs="+"); p.add_argument("--budget", type=int, default=1500)
    p = sub.add_parser("intent"); p.add_argument("intent"); p.add_argument("paths", nargs="*")
    p = sub.add_parser("ask"); p.add_argument("question"); p.add_argument("--limit", type=int, default=6)
    p = sub.add_parser("check"); p.add_argument("--ci", action="store_true",
                                                help="exit 1 if a hard decision is VIOLATED or ORPHANED")
    p = sub.add_parser("confirm"); p.add_argument("id"); p.add_argument("--note", default="")
    p = sub.add_parser("supersede"); p.add_argument("old"); _record_args(p)
    p = sub.add_parser("link"); p.add_argument("a"); p.add_argument("relation", choices=list(model.RELATIONS)); p.add_argument("b")
    p = sub.add_parser("retire"); p.add_argument("id"); p.add_argument("--reason", required=True)
    p = sub.add_parser("mine"); p.add_argument("--since", default="")
    sub.add_parser("export")
    p = sub.add_parser("report"); p.add_argument("-o", "--out", default="because-report.html")
    p = sub.add_parser("query"); p.add_argument("cypher")
    sub.add_parser("list")
    p = sub.add_parser("doctor"); p.add_argument("--ci", action="store_true", help="exit 1 on any error finding")
    p = sub.add_parser("impact"); p.add_argument("id")
    p = sub.add_parser("history"); p.add_argument("id")
    p = sub.add_parser("migrate"); p.add_argument("--apply", action="store_true")
    p = sub.add_parser("approve", help="accept a decision an agent proposed (needs a person at the terminal)")
    p.add_argument("id"); p.add_argument("--yes", action="store_true", help="skip the prompt (CI with BECAUSE_APPROVER set)")
    p = sub.add_parser("install-hooks", help="git pre-commit hook: refuse commits that break a hard decision")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("draft", help="draft decisions from a PR description and/or a diff")
    p.add_argument("--from-pr", metavar="FILE", help="PR description file, or - for stdin")
    p.add_argument("--from-diff", metavar="BASE", help="git ref to diff against, e.g. origin/main")
    p.add_argument("--record", action="store_true", help="store the drafts as proposals awaiting approval")
    sub.add_parser("pending", help="list decisions proposed by agents and waiting for approval")
    p = sub.add_parser("upgrade", help="re-record fingerprints after a because. upgrade (unchanged code only)")
    p.add_argument("--apply", action="store_true")
    sub.add_parser("mcp")
    sub.add_parser("hook")
    a = ap.parse_args(argv)

    if a.cmd == "hook":
        from . import hook
        return hook.main()
    if a.cmd == "mcp":
        if a.root:  # the server resolves the repo per call; pin it to the one asked for
            os.environ["BECAUSE_ROOT"] = str(Path(a.root).resolve())
        from . import mcp_server
        mcp_server.serve()
        return 0

    root = Path(a.root).resolve() if a.root else find_root()
    try:
        if a.cmd == "init":
            vp = init(root)
            print(f"Decision vault ready at {vp}. Commit it with your code.")
        elif a.cmd in ("record", "supersede"):
            nd = _new_decision(a)
            res = model.record(root, nd, supersedes=getattr(a, "old", ""))
            if _print(res, a.json):
                extra = f" (supersedes {res['supersedes']})" if res["supersedes"] else ""
                print(f"Recorded {res['id']}: {res['name']}{extra}")
                if res.get("note"):
                    print(res["note"])
        elif a.cmd == "why":
            res = context.for_paths(root, a.paths, a.budget)
            if _print(res, a.json):
                if not res["decisions"]:
                    print(res["note"])
                for d in res["decisions"]:
                    print(f"{_ICON[d['status']]}{d['id']} [{d['status']}] ({d['kind']}, {d['severity']}) {d['title']}")
                    print(f"     choice: {d['choice']}\n     why:    {d['why']}")
                    for r in d.get("rejected", []):
                        print(f"     rejected: {r['text']} -- {r['reason']}")
                    for r in d.get("replaced", []):
                        print(f"     replaced {r['id']} ({r['choice']}) because {r['reason']}")
                    for r in d.get("status_reasons", []):
                        print(f"     !! {r}")
        elif a.cmd == "intent":
            res = context.check_intent(root, a.intent, a.paths)
            if _print(res, a.json):
                print(f"{res['verdict']}: {res['summary']}")
                for c in res["hard_constraints"]:
                    print(f"  constraint {c['id']} [{c['status']}] {c['title']}: {c['choice']}")
        elif a.cmd == "ask":
            res = context.search(root, a.question, a.limit)
            if _print(res, a.json):
                for h in res["hits"]:
                    tag = "REJECTED " if h["kind"] == "rejected" else ""
                    print(f"{h['score']:.2f}  {h['decision_id']} {tag}{h['choice']}  -- {h['why']}"
                          + ("  (superseded)" if h["state"] != "active" else ""))
        elif a.cmd == "check":
            with open_vault(root, read_only=True) as conn:
                judged = model.validity(root, conn)
            bad_hard = [d for d in judged if d["severity"] == "hard" and d.get("approval") != "pending"
                        and d["status"] in (model.VIOLATED, model.ORPHANED)]
            if _print([{k: d.get(k) for k in ("id", "title", "severity", "status", "reasons", "evidence")}
                       for d in judged], a.json):
                for d in judged:
                    tag = "  (proposed, not yet approved)" if d.get("approval") == "pending" else ""
                    print(f"{_ICON[d['status']]}{d['id']} {d['status']:<9} {d['severity']:<4} {d['title']}{tag}")
                    for r in d["reasons"]:
                        print(f"       {r}")
                    for e in d.get("evidence") or []:
                        for ln in e.get("diff", [])[:6]:
                            print(f"         {ln}")
                ok = sum(d["status"] == "VALID" for d in judged)
                print(f"\n{ok}/{len(judged)} decisions verified against the code.")
            if a.ci and bad_hard:
                print(f"because: {len(bad_hard)} hard decision(s) broken: "
                      + ", ".join(d["id"] for d in bad_hard), file=sys.stderr)
                return 1
        elif a.cmd == "confirm":
            res = model.confirm(root, a.id, a.note)
            if _print(res, a.json):
                print(f"Confirmed {a.id}; re-baselined {', '.join(res['rebaselined']) or 'no anchors'}.")
        elif a.cmd == "link":
            model.link(root, a.a, a.relation, a.b)
            print(f"{a.a} {a.relation} {a.b}")
        elif a.cmd == "retire":
            model.retire(root, a.id, a.reason)
            print(f"Retired {a.id}.")
        elif a.cmd == "mine":
            res = capture.mine(root, a.since)
            if _print(res, a.json):
                print(f"Mined {len(res)} decision(s) from commit trailers.")
                for r in res:
                    print(f"  {r['id']}: {r['name']}")
        elif a.cmd == "export":
            for f in export.write(root):
                print(f"updated {f}")
        elif a.cmd == "report":
            print(f"wrote {report.build(root, Path(a.out))}")
        elif a.cmd == "query":
            up = a.cypher.upper()
            if any(w in up for w in ("CREATE", "MERGE", "DELETE", "SET ", "REMOVE", "DROP")):
                print("query is read-only; use the record/supersede/confirm commands", file=sys.stderr)
                return 2
            with open_vault(root, read_only=True) as conn:
                print(json.dumps(rows(conn, a.cypher), indent=2, default=str))
        elif a.cmd == "doctor":
            res = integrity.doctor(root)
            if _print(res, a.json):
                icon = {"error": "X ", "warning": "! ", "info": "i "}
                for f in res["findings"]:
                    print(f"{icon[f['level']]} {f['code']:<22} {f['message']}")
                n = res["counts"]
                print(f"\n{res['decisions']} active decisions: {n['error']} error(s), {n['warning']} warning(s), {n['info']} note(s)."
                      + (" Vault is healthy." if res["healthy"] else ""))
            if a.ci and not res["healthy"]:
                return 1
        elif a.cmd == "impact":
            res = integrity.impact(root, a.id)
            if _print(res, a.json):
                print(res["summary"])
                for d in res["downstream"]:
                    print(f"  {'  ' * (d['hops'] - 1)}<- {d['id']} [{d['state']}, {d['severity']}] {d['title']}")
                if res["builds_on"]:
                    print("Builds on: " + ", ".join(f"{u['id']} {u['title']}" for u in res["builds_on"]))
                if res["files_affected"]:
                    print("Paths governed downstream: " + ", ".join(res["files_affected"]))
        elif a.cmd == "history":
            res = integrity.history(root, a.id)
            if _print(res, a.json):
                d = res["decision"]
                print(f"{d['id']} {d['title']} [{d['state']}]")
                for e in res["timeline"]:
                    print(f"  {(e['at'] or '')[:10]}  {e['event']}{': ' + e['detail'] if e['detail'] else ''}")
                for r in res["replaced"]:
                    print(f"  replaced {r['id']} {r['title']}: {r['reason']}")
                for c2 in res["note_commits"]:
                    print(f"  note edit: {c2}")
        elif a.cmd == "migrate":
            moves = integrity.migrations(root)
            if a.apply:
                done = integrity.apply_migrations(root, moves)
                if _print({"applied": done, "unresolved": [m for m in moves if not m["to"]]}, a.json):
                    for m in done:
                        print(f"re-anchored {m['id']}: {m['from']} -> {m['to']} ({m['how']})")
                    for m in moves:
                        if not m["to"]:
                            print(f"no new home for {m['id']} {m['from']}: supersede or retire it")
            elif _print(moves, a.json):
                if not moves:
                    print("Every anchor still points at existing code.")
                for m in moves:
                    print(f"{m['id']}: {m['from']} -> {m['to'] or '?'} ({m['how']})")
                if any(m["to"] for m in moves):
                    print("\nRun `because migrate --apply` to re-anchor these.")
        elif a.cmd == "approve":
            approver = os.environ.get("BECAUSE_APPROVER") or gitops.user(root)
            if any(os.environ.get(v) for v in ("CLAUDECODE", "CURSOR_AGENT", "CODEX_SANDBOX", "BECAUSE_AGENT")) \
                    and not os.environ.get("BECAUSE_APPROVER"):
                print("because: approve must be run by a person, not from inside a coding agent.", file=sys.stderr)
                return 2
            if not a.yes:
                if not sys.stdin.isatty():
                    print("because: approve needs a terminal (or --yes with BECAUSE_APPROVER set).", file=sys.stderr)
                    return 2
                if input(f"Type {a.id} to approve it as {approver}: ").strip() != a.id:
                    print("Not approved.")
                    return 1
            elif not os.environ.get("BECAUSE_APPROVER"):
                print("because: --yes requires BECAUSE_APPROVER to name who approves.", file=sys.stderr)
                return 2
            res = model.approve(root, a.id, approver)
            if _print(res, a.json):
                print(f"Approved {a.id} as {approver}" + (f"; {res['superseded']} is now superseded." if res["superseded"] else "."))
        elif a.cmd == "install-hooks":
            git_dir = gitops._git(root, "rev-parse", "--git-path", "hooks")
            if not git_dir:
                print("because: not a git repository.", file=sys.stderr)
                return 2
            hook_path = (root / git_dir) if not Path(git_dir).is_absolute() else Path(git_dir)
            hook_path.mkdir(parents=True, exist_ok=True)
            target = hook_path / "pre-commit"
            if target.exists() and "because check" not in target.read_text(errors="replace") and not a.force:
                print(f"because: {target} already exists; add `because check --ci` to it, or rerun with --force.",
                      file=sys.stderr)
                return 2
            target.write_text("#!/bin/sh\n# Installed by `because install-hooks`: block commits that break a hard decision.\n"
                              "# Agents and people go through the same gate. Skip once with: git commit --no-verify\n"
                              "exec because check --ci\n")
            target.chmod(0o755)
            print(f"Installed {target}. Commits that break a hard decision now stop with the reason.")
        elif a.cmd == "draft":
            from . import draft
            drafts = []
            if a.from_pr:
                text = sys.stdin.read() if a.from_pr == "-" else Path(a.from_pr).read_text(encoding="utf-8")
                drafts += draft.from_text(text, source="pull request")
            if a.from_diff:
                drafts += draft.from_diff(root, a.from_diff)
            recorded = []
            if a.record:
                for dr in drafts:
                    nd = model.NewDecision(**{k: dr[k] for k in ("title", "choice", "rationale", "rejected", "kind",
                                                                 "severity", "anchors", "checks", "source")},
                                           agent="because-draft")
                    try:
                        recorded.append(model.record(root, nd)["id"])
                    except ValueError as e:
                        print(f"skipped {dr['title']!r}: {e}", file=sys.stderr)
            if _print({"drafts": drafts, "recorded": recorded}, a.json):
                for dr in drafts:
                    print(f"- {dr['title']}  [{dr['confidence']} confidence]\n    why: {dr['rationale']}")
                    for r in dr["rejected"]:
                        print(f"    rejected: {r['text']} -- {r['reason']}")
                    for c in dr["checks"]:
                        print(f"    check: {c}")
                if not drafts:
                    print("No decisions found. A PR description needs a Decision and a Why section.")
                if recorded:
                    print(f"Recorded {len(recorded)} proposal(s): {', '.join(recorded)}. Review with `because pending`.")
        elif a.cmd == "pending":
            with open_vault(root, read_only=True) as conn:
                ds = [d for d in model.load(conn) if d["approval"] == "pending"]
            if _print(ds, a.json):
                for d in ds:
                    print(f"{d['id']} {d['title']}  (proposed by {d['agent'] or 'agent'}"
                          + (f", would supersede {d['proposed_supersedes']}" if d["proposed_supersedes"] else "") + ")")
                print(f"{len(ds)} proposal(s) waiting. Approve with `because approve <id>`.")
        elif a.cmd == "upgrade":
            res = integrity.upgrade(root, apply=a.apply)
            if _print(res, a.json):
                for r in res:
                    print(f"{'re-recorded' if a.apply else 'would re-record'} {r['id']} {r['anchor']} (code unchanged)")
                print(f"{len(res)} anchor(s) on an older fingerprint scheme." + ("" if a.apply or not res else " Run `because upgrade --apply`."))
        elif a.cmd == "list":
            with open_vault(root, read_only=True) as conn:
                ds = model.load(conn, include_inactive=True)
            if _print(ds, a.json):
                for d in ds:
                    print(f"{d['id']}  {d['state']:<10} {d['severity']:<4} {d['title']}")
    except (VaultNotFound, ValueError) as e:
        print(f"because: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
