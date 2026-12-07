"""Recording decisions and judging whether they still hold.

Graph schema (every node is a Markdown note in .because/):

  (:Decision {id, title, kind, severity, state, context, choice, rationale, checks[],
              author, agent, source, recorded_at, recorded_commit, reviewed_at})
  (:Decision)-[:ANCHORED_TO {symbol, hash, anchor_kind}]->(:Path {path, kind})
  (:Decision)-[:REJECTED]->(:Alternative {text, reason, decision_id})
  (:Decision)-[:SUPERSEDES {reason, at}]->(:Decision)
  (:Decision)-[:DEPENDS_ON]->(:Decision)
  (:Decision)-[:CONFLICTS_WITH]->(:Decision)
  (:Decision)-[:ABOUT]->(:Topic {name})

Decisions are append-only: you never rewrite rationale, you supersede it, so
the reason something was reversed is kept forever.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from . import anchors as anc
from . import paths
from . import checks as chk
from . import gitops
from .vault import note_name, open_vault, rows

KINDS = ("decision", "constraint", "convention")
SEVERITIES = ("hard", "soft")
RELATIONS = {"depends_on": "DEPENDS_ON", "conflicts_with": "CONFLICTS_WITH"}

# validity states, most severe first
VIOLATED, ORPHANED, DRIFTED, AT_RISK, VALID = "VIOLATED", "ORPHANED", "DRIFTED", "AT_RISK", "VALID"
_RANK = {VIOLATED: 0, ORPHANED: 1, DRIFTED: 2, AT_RISK: 3, VALID: 4}


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


@dataclass
class NewDecision:
    title: str
    choice: str
    rationale: str
    context: str = ""
    kind: str = "decision"
    severity: str = "soft"
    anchors: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)   # [{"text":..., "reason":...}]
    topics: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)
    source: str = ""          # "PR #142", "incident INC-88", "session", "commit abc123"
    agent: str = ""           # "claude-code", "cursor", "" for a human
    author: str = ""

    def validate(self) -> list[str]:
        errs = []
        if not self.title.strip():
            errs.append("title is required")
        if not self.choice.strip():
            errs.append("choice is required: what was decided")
        if not self.rationale.strip():
            errs.append("rationale is required: why. A decision without a why is just a rule.")
        if self.kind not in KINDS:
            errs.append(f"kind must be one of {KINDS}")
        if self.severity not in SEVERITIES:
            errs.append(f"severity must be one of {SEVERITIES}")
        for c in self.checks:
            e = chk.validate(c)
            if e:
                errs.append(e)
        for a in self.anchors:
            e = paths.problem(a.partition("#")[0].strip())
            if e:
                errs.append(f"anchor {a!r}: {e}")
        for r in self.rejected:
            if not r.get("text") or not r.get("reason"):
                errs.append("each rejected alternative needs 'text' and 'reason'")
        return errs


def _next_id(conn, title: str = "") -> str:
    """Short random ids: two branches recording decisions at once never collide on merge.
    BECAUSE_STABLE_IDS=1 derives the id from the title instead (reproducible demos/tests)."""
    taken = {x["id"] for x in rows(conn, "MATCH (d:Decision) RETURN d.id AS id")}
    if os.environ.get("BECAUSE_STABLE_IDS") and title:
        did = "D-" + hashlib.sha1(title.encode()).hexdigest()[:5]
        if did not in taken:
            return did
    while True:
        did = "D-" + secrets.token_hex(3)[:5]
        if did not in taken:
            return did


def record(root: Path, d: NewDecision, supersedes: str = "", supersede_reason: str = "") -> dict:
    errs = d.validate()
    if errs:
        raise ValueError("; ".join(errs))
    root = Path(root)
    parsed = [anc.Anchor.parse(a) for a in d.anchors]
    fps = []
    for a in parsed:
        kind, h = anc.fingerprint(root, a)
        if kind == "missing":
            raise ValueError(f"anchor {a} does not exist in the working tree")
        fps.append({"path": a.path, "symbol": a.symbol, "hash": h, "kind": kind,
                    "path_kind": "dir" if kind == "dir" else "file",
                    "name": a.path})
    pending = bool(d.agent) and not os.environ.get("BECAUSE_AUTO_APPROVE")
    with open_vault(root) as conn:
        if supersedes and not rows(conn, "MATCH (o:Decision {id: $id}) RETURN o.id AS id",
                                   {"id": supersedes}):
            raise ValueError(f"cannot supersede {supersedes}: no such decision")
        from . import integrity  # lazy: integrity builds on this module
        others = [x for x in rows(conn, """MATCH (x:Decision {state: 'active'})
                                          RETURN x.id AS id, x.checks AS checks""") if x["id"] != supersedes]
        clash = integrity.contradictions(others, {"id": "(new)", "checks": d.checks})
        if clash:
            raise ValueError("this decision contradicts an active one: " + "; ".join(f["message"] for f in clash)
                             + ". Supersede that decision instead, or change the rule.")
        for dep in d.depends_on:
            if not rows(conn, "MATCH (o:Decision {id: $id}) RETURN o.id AS id", {"id": dep}):
                raise ValueError(f"depends_on {dep}: no such decision")
        did = _next_id(conn, d.title)
        props = {
            "name": note_name(did, d.title), "id": did, "title": d.title.strip(), "kind": d.kind,
            "severity": d.severity, "state": "active", "context": d.context.strip(),
            "choice": d.choice.strip(), "rationale": d.rationale.strip(), "checks": d.checks,
            "author": d.author or gitops.user(root), "agent": d.agent, "source": d.source,
            "recorded_at": _now(), "recorded_commit": gitops.head(root),
            # provenance: decisions proposed by an agent wait for a person to approve them
            "approval": "pending" if pending else "approved",
            "approved_by": "" if pending else (d.author or gitops.user(root)),
        }
        if pending and supersedes:  # an agent may propose replacing a decision, not replace it
            props["proposed_supersedes"] = supersedes
            props["proposed_reason"] = supersede_reason or d.rationale
        conn.autocommit = False
        try:
            conn.execute("CREATE (d:Decision) SET d = $p", {"p": props})
            conn.execute("""
                UNWIND $anchors AS a
                MATCH (d:Decision {id: $id})
                MERGE (p:Path {name: a.name})
                  ON CREATE SET p.path = a.path, p.kind = a.path_kind
                CREATE (d)-[:ANCHORED_TO {symbol: a.symbol, hash: a.hash, anchor_kind: a.kind}]->(p)""",
                {"id": did, "anchors": fps})
            conn.execute("""
                UNWIND range(0, size($alts) - 1) AS i
                WITH i, $alts[i] AS alt
                MATCH (d:Decision {id: $id})
                CREATE (d)-[:REJECTED]->(:Alternative {name: $id + ' alt' + toString(i + 1) + ' ' + alt.short,
                        text: alt.text, reason: alt.reason, decision_id: $id})""",
                {"id": did, "alts": [{"text": r["text"].strip(), "reason": r["reason"].strip(),
                                      "short": note_name(r["text"], limit=50)} for r in d.rejected]})
            conn.execute("""
                UNWIND $topics AS t
                MATCH (d:Decision {id: $id})
                MERGE (topic:Topic {name: t})
                CREATE (d)-[:ABOUT]->(topic)""",
                {"id": did, "topics": [note_name(t.lower(), limit=40) for t in d.topics]})
            conn.execute("""
                UNWIND $deps AS dep
                MATCH (d:Decision {id: $id}), (o:Decision {id: dep})
                CREATE (d)-[:DEPENDS_ON]->(o)""", {"id": did, "deps": d.depends_on})
            if supersedes and not pending:
                conn.execute("""
                    MATCH (d:Decision {id: $id}), (o:Decision {id: $old})
                    SET o.state = 'superseded'
                    CREATE (d)-[:SUPERSEDES {reason: $reason, at: $at}]->(o)""",
                    {"id": did, "old": supersedes, "reason": supersede_reason or d.rationale,
                     "at": _now()})
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.autocommit = True
    return {"id": did, "name": props["name"], "anchors": [str(a) for a in parsed],
            "supersedes": None if pending else (supersedes or None), "approval": props["approval"],
            **({"note": "Recorded as a proposal. A person approves it with `because approve "
                + did + "`" + (f"; {supersedes} stays active until then." if supersedes else ".")} if pending else {})}


def approve(root: Path, did: str, approver: str) -> dict:
    """A person accepts an agent's proposal. Applies any supersession it proposed."""
    root = Path(root)
    with open_vault(root) as conn:
        r = rows(conn, """MATCH (d:Decision {id: $id}) RETURN d.approval AS approval,
                          d.proposed_supersedes AS old, d.proposed_reason AS reason, d.state AS state""", {"id": did})
        if not r:
            raise ValueError(f"unknown decision {did}")
        r = r[0]
        if r["state"] != "active":
            raise ValueError(f"{did} is {r['state']}")
        conn.autocommit = False
        try:
            conn.execute("""MATCH (d:Decision {id: $id}) SET d.approval = 'approved', d.approved_by = $by,
                            d.approved_at = $at""", {"id": did, "by": approver, "at": _now()})
            if r["old"]:
                conn.execute("""MATCH (d:Decision {id: $id}), (o:Decision {id: $old})
                                SET o.state = 'superseded'
                                CREATE (d)-[:SUPERSEDES {reason: $reason, at: $at}]->(o)""",
                             {"id": did, "old": r["old"], "reason": r["reason"] or "", "at": _now()})
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.autocommit = True
    return {"id": did, "approved_by": approver, "superseded": r["old"] or None}


def link(root: Path, a: str, relation: str, b: str) -> None:
    rel = RELATIONS.get(relation)
    if not rel:
        raise ValueError(f"relation must be one of {list(RELATIONS)}")
    with open_vault(root) as conn:
        r = rows(conn, f"""MATCH (x:Decision {{id: $a}}), (y:Decision {{id: $b}})
                          MERGE (x)-[:{rel}]->(y) RETURN x.id AS a""", {"a": a, "b": b})
    if not r:
        raise ValueError(f"unknown decision {a} or {b}")


def retire(root: Path, did: str, reason: str) -> None:
    with open_vault(root) as conn:
        r = rows(conn, """MATCH (d:Decision {id: $id}) SET d.state = 'retired',
                          d.retired_reason = $reason, d.retired_at = $at RETURN d.id AS id""",
                 {"id": did, "reason": reason, "at": _now()})
    if not r:
        raise ValueError(f"unknown decision {did}")


def confirm(root: Path, did: str, note: str = "") -> dict:
    """A person (or agent) re-read the code and says the decision still holds: re-baseline."""
    root = Path(root)
    with open_vault(root) as conn:
        anchors = rows(conn, """MATCH (d:Decision {id: $id})-[a:ANCHORED_TO]->(p:Path)
                                RETURN p.path AS path, a.symbol AS symbol""", {"id": did})
        if not rows(conn, "MATCH (d:Decision {id: $id}) RETURN d.id AS id", {"id": did}):
            raise ValueError(f"unknown decision {did}")
        updated = []
        for a in anchors:
            kind, h = anc.fingerprint(root, anc.Anchor(a["path"], a["symbol"] or ""))
            if kind in ("missing", "unsafe"):
                raise ValueError(f"{a['path']}#{a['symbol']} is gone or outside the repo; supersede or retire {did} instead")
            if kind == "unparseable":
                raise ValueError(f"{a['path']} does not parse; fix it before confirming {did}")
            conn.execute("""MATCH (d:Decision {id: $id})-[a:ANCHORED_TO]->(p:Path {path: $path})
                            WHERE a.symbol = $symbol SET a.hash = $h""",
                         {"id": did, "path": a["path"], "symbol": a["symbol"] or "", "h": h})
            updated.append(a["path"])
        conn.execute("""MATCH (d:Decision {id: $id}) SET d.reviewed_at = $at,
                        d.reviewed_commit = CASE WHEN $c = "" THEN null ELSE $c END,
                        d.review_note = $note""",
                     {"id": did, "at": _now(), "c": gitops.head(root), "note": note})
    return {"id": did, "rebaselined": updated}


# --------------------------------------------------------------------------- validity
def _evaluate(root: Path, d: dict) -> dict:
    """Status plus the evidence for it: which anchor, which lines, which commit, which check."""
    reasons, status, evidence = [], VALID, []
    worse = lambda s: min(status, s, key=_RANK.get)  # noqa: E731
    for a in d["anchors"]:
        anchor = anc.Anchor(a["path"], a["symbol"] or "")
        kind, h = anc.fingerprint(root, anchor)
        label = str(anchor)
        if kind == "unsafe":
            reasons.append(f"anchor {label} points outside the repository and is ignored")
            status = worse(ORPHANED)
        elif kind == "missing":
            reasons.append(f"anchor {label} no longer exists")
            status = worse(ORPHANED)
        elif kind == "unparseable":
            reasons.append(f"{a['path']} does not parse, so {label} can't be verified until it does")
            status = worse(DRIFTED)
        elif a["hash"] and h != a["hash"] and a["hash"] not in anc.legacy_fingerprints(root, anchor):
            since = d.get("since_commit") or ""
            moved = gitops.commits_since(root, since, a["path"], d.get("since_time") or "")
            meant = gitops.commits_mentioning(root, since, a["path"], d["id"], d.get("since_time") or "")
            reasons.append(f"{label} changed since the decision was recorded or last confirmed"
                           + (f" (by: {'; '.join(moved[:3])})" if moved else "")
                           + (f"; the change names {d['id']} in {meant[0].split()[0]}, so it looks intentional:"
                              f" confirm or supersede" if meant else ""))
            excerpt = gitops.diff_excerpt(root, since, a["path"], lines=anc.symbol_lines(root, anchor))
            evidence.append({"kind": "drift", "anchor": label, "commits": moved[:3], "intentional": bool(meant),
                             "diff": excerpt})
            status = worse(DRIFTED)
    for c in d["checks"] or []:
        res = chk.run(root, c)
        if not res.ok:
            reasons.append(f"check failed: {c} -> {'; '.join(res.evidence)}")
            evidence.append({"kind": "check", "check": c, "lines": res.evidence})
            status = VIOLATED
    return {"status": status, "reasons": reasons, "evidence": evidence, "confidence": confidence(d)}


_CODE_RULE = re.compile(r"^\s*(calls|never-calls|arg|value|config)\s*:")


def confidence(d: dict) -> str:
    """How much a VALID status can be trusted. high: a rule reads the code's structure and a
    symbol is anchored; medium: some rule or a symbol anchor; low: only whole files or folders."""
    checks = d.get("checks") or []
    symbols = any(a.get("symbol") for a in d.get("anchors") or [])
    if symbols and any(_CODE_RULE.match(c) for c in checks):
        return "high"
    if checks or symbols:
        return "medium"
    return "low"


def load(conn, ids: list[str] | None = None, include_inactive: bool = False) -> list[dict]:
    return rows(conn, """
        MATCH (d:Decision)
        WHERE ($ids IS NULL OR d.id IN $ids) AND ($all OR d.state = 'active')
        OPTIONAL MATCH (d)-[a:ANCHORED_TO]->(p:Path)
        WITH d, collect(CASE WHEN p IS NULL THEN NULL
                        ELSE {path: p.path, symbol: a.symbol, hash: a.hash} END) AS anchors
        OPTIONAL MATCH (d)-[:REJECTED]->(alt:Alternative)
        WITH d, anchors, collect(CASE WHEN alt IS NULL THEN NULL
                                 ELSE {text: alt.text, reason: alt.reason} END) AS rejected
        OPTIONAL MATCH (d)-[:ABOUT]->(t:Topic)
        WITH d, anchors, rejected, collect(t.name) AS topics
        OPTIONAL MATCH (d)-[s:SUPERSEDES]->(old:Decision)
        WITH d, anchors, rejected, topics,
             collect(CASE WHEN old IS NULL THEN NULL
                     ELSE {id: old.id, title: old.title, choice: old.choice, reason: s.reason} END) AS replaced
        OPTIONAL MATCH (d)-[:DEPENDS_ON]->(dep:Decision)
        WITH d, anchors, rejected, topics, replaced, collect(dep.id) AS depends_on
        OPTIONAL MATCH (d)-[:CONFLICTS_WITH]-(cf:Decision)
        RETURN d.id AS id, d.title AS title, d.kind AS kind, d.severity AS severity,
               d.state AS state, d.context AS context, d.choice AS choice,
               d.rationale AS rationale, d.checks AS checks, d.source AS source,
               d.author AS author, d.agent AS agent, d.recorded_at AS recorded_at,
               coalesce(d.approval, 'approved') AS approval, d.approved_by AS approved_by,
               d.proposed_supersedes AS proposed_supersedes,
               coalesce(d.reviewed_commit, d.recorded_commit) AS since_commit,
               coalesce(d.reviewed_at, d.recorded_at) AS since_time,
               anchors, rejected, topics, replaced, depends_on,
               collect(DISTINCT cf.id) AS conflicts_with
        ORDER BY d.recorded_at""", {"ids": ids, "all": include_inactive})


def _closure(by_id: dict, start: list[str]) -> set[str]:
    """`start` plus everything it depends on, transitively. Cycle-safe, no depth limit."""
    seen, stack = set(), list(start)
    while stack:
        i = stack.pop()
        if i in seen or i not in by_id:
            continue
        seen.add(i)
        stack.extend(by_id[i]["depends_on"])
    return seen


def _chain_to_broken(by_id: dict, start: str, broken: set[str]) -> list[str] | None:
    """Shortest DEPENDS_ON path from `start` to a broken decision (breadth-first, cycle-safe)."""
    prev, frontier, seen = {}, [start], {start}
    while frontier:
        nxt = []
        for i in frontier:
            for dep in by_id.get(i, {}).get("depends_on", []):
                if dep in seen:
                    continue
                seen.add(dep)
                prev[dep] = i
                if dep in broken:
                    chain = [dep]
                    while chain[-1] != start:
                        chain.append(prev[chain[-1]])
                    return chain[::-1]
                nxt.append(dep)
        frontier = nxt
    return None


def validity(root: Path, conn, ids: list[str] | None = None) -> list[dict]:
    """Judge active decisions against the working tree, then propagate risk along DEPENDS_ON.

    With `ids`, only those decisions and the ones they depend on (transitively) are evaluated,
    so asking about one file stays fast in a large vault. Risk propagation has no hop limit
    and terminates on dependency cycles."""
    root = Path(root)
    if ids is not None:  # load only what is asked about and what it builds on
        deps: dict = {}
        for r in rows(conn, """MATCH (a:Decision {state: 'active'})-[:DEPENDS_ON]->(b:Decision {state: 'active'})
                               RETURN a.id AS a, b.id AS b"""):
            deps.setdefault(r["a"], []).append(r["b"])
        wanted = _closure({i: {"depends_on": deps.get(i, [])} for i in set(deps) | set(ids)
                           | {b for v in deps.values() for b in v}}, ids)
        decisions = load(conn, ids=sorted(wanted))
    else:
        decisions = load(conn)
    by_id = {d["id"]: d for d in decisions}
    scope = _closure(by_id, [i for i in ids if i in by_id]) if ids is not None else set(by_id)
    for i in scope:
        by_id[i].update(_evaluate(root, by_id[i]))
    broken = {i for i in scope if by_id[i]["status"] in (VIOLATED, ORPHANED)}
    for i in sorted(scope):
        d = by_id[i]
        if broken and d["status"] in (VALID, DRIFTED):
            chain = _chain_to_broken(by_id, i, broken)
            if chain:
                d["status"] = AT_RISK if d["status"] == VALID else d["status"]
                d["reasons"].append("depends on broken decision: " + " -> ".join(chain))
    out = [by_id[i] for i in scope if ids is None or i in ids]
    return sorted(out, key=lambda d: (_RANK[d["status"]], d["id"]))
