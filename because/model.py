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
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from . import anchors as anc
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
    with open_vault(root) as conn:
        if supersedes and not rows(conn, "MATCH (o:Decision {id: $id}) RETURN o.id AS id",
                                   {"id": supersedes}):
            raise ValueError(f"cannot supersede {supersedes}: no such decision")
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
        }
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
            if supersedes:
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
            "supersedes": supersedes or None}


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
            if kind == "missing":
                raise ValueError(f"{a['path']}#{a['symbol']} is gone; supersede or retire {did} instead")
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
    reasons, status = [], VALID
    for a in d["anchors"]:
        kind, h = anc.fingerprint(root, anc.Anchor(a["path"], a["symbol"] or ""))
        label = f"{a['path']}#{a['symbol']}" if a["symbol"] else a["path"]
        if kind == "missing":
            reasons.append(f"anchor {label} no longer exists")
            status = min(status, ORPHANED, key=_RANK.get)
        elif a["hash"] and h != a["hash"] and anc.legacy_fingerprint(
                root, anc.Anchor(a["path"], a["symbol"] or "")) != a["hash"]:
            moved = gitops.commits_since(root, d.get("since_commit") or "", a["path"],
                                         d.get("since_time") or "")
            reasons.append(f"{label} changed since the decision was recorded or last confirmed"
                           + (f" (by: {'; '.join(moved[:3])})" if moved else ""))
            status = min(status, DRIFTED, key=_RANK.get)
    for c in d["checks"] or []:
        res = chk.run(root, c)
        if not res.ok:
            reasons.append(f"check failed: {c} -> {'; '.join(res.evidence)}")
            status = VIOLATED
    return {"status": status, "reasons": reasons}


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
               coalesce(d.reviewed_commit, d.recorded_commit) AS since_commit,
               coalesce(d.reviewed_at, d.recorded_at) AS since_time,
               anchors, rejected, topics, replaced, depends_on,
               collect(DISTINCT cf.id) AS conflicts_with
        ORDER BY d.recorded_at""", {"ids": ids, "all": include_inactive})


def validity(root: Path, conn, ids: list[str] | None = None) -> list[dict]:
    """Judge every active decision against the working tree, then propagate risk along DEPENDS_ON."""
    root = Path(root)
    decisions = load(conn)  # all active: dependencies may sit outside `ids`
    by_id = {d["id"]: d for d in decisions}
    for d in decisions:
        d.update(_evaluate(root, d))
    broken = [d["id"] for d in decisions if d["status"] in (VIOLATED, ORPHANED)]
    if broken:
        # a decision built on a broken one is at risk, however many hops away
        for r in rows(conn, """
                MATCH path = (d:Decision {state: 'active'})-[:DEPENDS_ON*1..6]->(b:Decision)
                WHERE b.id IN $broken
                RETURN d.id AS id, [n IN nodes(path) | n.id] AS chain""", {"broken": broken}):
            d = by_id.get(r["id"])
            if d and d["status"] in (VALID, DRIFTED):
                d["status"] = AT_RISK if d["status"] == VALID else d["status"]
                d["reasons"].append("depends on broken decision: " + " -> ".join(r["chain"]))
    out = [d for d in decisions if ids is None or d["id"] in ids]
    return sorted(out, key=lambda d: (_RANK[d["status"]], d["id"]))
