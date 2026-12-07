"""Graph integrity, impact analysis, history and anchor migration.

  doctor   - is the vault itself healthy? malformed notes, duplicate ids, dependency cycles,
             decisions built on replaced ones, active conflicts, contradicting checks,
             likely duplicate decisions, decisions nothing can verify.
  impact   - what is downstream of a decision: everything that depends on it, how far away,
             and which files those decisions govern.
  history  - a decision's supersession chain both ways, reviews, and the git log of its note.
  migrate  - anchors whose code moved: follow git renames, or find the symbol elsewhere.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import relate
import yaml

from . import anchors as anc
from . import checks as chk
from . import gitops, lang, paths, safety
from .embed import embed
from .vault import VAULT_DIR, open_vault, rows

REQUIRED = {"Decision": ("id", "title", "choice", "rationale", "state"),
            "Alternative": ("text", "reason"), "Path": ("path",), "Topic": ("name",)}
_LINK = re.compile(r"\[\[(.+?)\]\]")


def _finding(level: str, code: str, message: str, ids=()) -> dict:
    return {"level": level, "code": code, "message": message, "ids": list(ids)}


# --------------------------------------------------------------------------- doctor
def _scan_notes(root: Path) -> tuple[list[dict], set[str]]:
    """Parse every note ourselves, so a broken file is reported rather than crashing a load."""
    out, keys = [], set()
    vp = Path(root) / VAULT_DIR
    notes = [p for p in vp.rglob("*.md") if ".relate" not in p.parts and p.name not in ("index.md", "log.md")]
    for p in notes:
        rel = p.relative_to(vp).with_suffix("").as_posix()
        keys.add(rel)
    for p in notes:
        rel = p.relative_to(vp).with_suffix("").as_posix()
        label = rel.split("/", 1)[0]
        if p.is_symlink():
            out.append(_finding("error", "unsafe-path", f"{rel}.md is a symlink; vault notes must be regular files"))
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if re.search(r"^(<{7}|>{7})( |$)", text, re.M):
            out.append(_finding("error", "merge-conflict", f"{rel}.md has unresolved git conflict markers; "
                                "keep one side (or record a new decision that supersedes both) and remove the markers"))
            continue
        m = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.S)
        if not m:
            out.append(_finding("error", "note-unparseable", f"{rel}.md has no frontmatter block"))
            continue
        try:
            fm = yaml.safe_load(m.group(1)) or {}
        except yaml.YAMLError as e:
            out.append(_finding("error", "note-yaml", f"{rel}.md frontmatter is not valid YAML: {str(e).splitlines()[0]}"))
            continue
        if not isinstance(fm, dict):
            out.append(_finding("error", "note-yaml", f"{rel}.md frontmatter is not a mapping"))
            continue
        body_reasons = safety.screen(text)
        if body_reasons:
            out.append(_finding("error", "suspicious-text", f"{rel}.md looks like it is trying to instruct an agent ({'; '.join(body_reasons)}); its text is withheld from agent context until a person fixes it",
                                [fm.get("id", "")] if label == "Decision" else [fm.get("decision_id", "")]))
        if label == "Path" and fm.get("path"):
            try:
                paths.resolve(root, str(fm["path"]))
            except paths.UnsafePath as e:
                out.append(_finding("error", "unsafe-path", f"{rel}.md anchors outside the repository: {e}"))
        missing = [f for f in REQUIRED.get(label, ()) if not fm.get(f)]
        if missing:
            out.append(_finding("error", "note-fields", f"{rel}.md is missing {', '.join(missing)}", [fm.get("id", "")] if label == "Decision" else []))
        for c in fm.get("checks") or []:
            err = chk.validate(str(c))
            if err:
                out.append(_finding("error", "check-syntax", f"{fm.get('id', rel)}: {err}", [fm.get("id", "")]))
        for k, v in fm.items():
            if k.isupper():
                for e in v if isinstance(v, list) else [v]:
                    target = e.get("target") if isinstance(e, dict) else e
                    lm = _LINK.search(str(target or ""))
                    if lm and lm.group(1) not in keys:
                        out.append(_finding("error", "broken-link", f"{rel}.md {k} points to a missing note: {lm.group(1)}",
                                            [fm.get("id", "")] if label == "Decision" else []))
    return out, keys


def doctor(root: Path) -> dict:
    root = Path(root)
    findings, _ = _scan_notes(root)
    try:
        active = _graph_findings(root, findings)
    except relate.Error as e:  # the engine refused the vault: report it, don't crash
        findings.append(_finding("error", "vault-unreadable", f"Relate could not open the vault: {e}"))
        active = []
    order = {"error": 0, "warning": 1, "info": 2}
    findings.sort(key=lambda f: (order[f["level"]], f["code"]))
    counts = {k: sum(f["level"] == k for f in findings) for k in order}
    return {"healthy": counts["error"] == 0, "counts": counts, "decisions": len(active), "findings": findings}


def _cycles(edges: dict) -> list[list[str]]:
    """Strongly connected components with more than one node (or a self-loop): every dependency
    loop, found once, in linear time and with no depth limit (Tarjan's algorithm, iterative)."""
    index, low, on, stack, out, counter = {}, {}, set(), [], [], [0]
    for start in list(edges):
        if start in index:
            continue
        work = [(start, iter(edges.get(start, [])))]
        index[start] = low[start] = counter[0]; counter[0] += 1
        stack.append(start); on.add(start)
        while work:
            v, it = work[-1]
            nxt = next(it, None)
            if nxt is not None:
                if nxt not in index:
                    index[nxt] = low[nxt] = counter[0]; counter[0] += 1
                    stack.append(nxt); on.add(nxt)
                    work.append((nxt, iter(edges.get(nxt, []))))
                elif nxt in on:
                    low[v] = min(low[v], index[nxt])
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop(); on.discard(w); comp.append(w)
                    if w == v:
                        break
                if len(comp) > 1 or v in edges.get(v, []):
                    out.append(sorted(comp))
    return out


def _graph_findings(root: Path, findings: list) -> list:
    with open_vault(root, read_only=True) as conn:
        for r in rows(conn, "MATCH (d:Decision) WITH d.id AS id, count(*) AS n WHERE n > 1 RETURN id, n"):
            findings.append(_finding("error", "duplicate-id", f"{r['n']} notes share id {r['id']}", [r["id"]]))
        edges: dict = {}
        for r in rows(conn, "MATCH (a:Decision)-[:DEPENDS_ON]->(b:Decision) RETURN a.id AS a, b.id AS b"):
            edges.setdefault(r["a"], []).append(r["b"])
        for cycle in _cycles(edges):
            findings.append(_finding("error", "dependency-cycle", "decisions depend on each other in a loop: " + " → ".join(cycle + [cycle[0]]), cycle))
        for r in rows(conn, """MATCH (n:Decision)-[:SUPERSEDES]->(o:Decision)
                               WITH o, collect(n.id) AS by WHERE size(by) > 1
                               RETURN o.id AS o, by"""):
            findings.append(_finding("error", "superseded-twice", f"{r['o']} was superseded by {', '.join(sorted(r['by']))} "
                                     "(probably on two branches); keep one and supersede or retire the other", [r["o"], *r["by"]]))
        for r in rows(conn, """MATCH (d:Decision {state: 'active'})-[:DEPENDS_ON]->(o:Decision)
                               WHERE o.state <> 'active' RETURN d.id AS d, o.id AS o, o.state AS s"""):
            findings.append(_finding("warning", "depends-on-inactive", f"{r['d']} still depends on {r['o']}, which is {r['s']}; point it at the replacement", [r["d"], r["o"]]))
        for r in rows(conn, """MATCH (a:Decision {state: 'active'})-[:CONFLICTS_WITH]-(b:Decision {state: 'active'})
                               WHERE a.id < b.id RETURN a.id AS a, b.id AS b"""):
            findings.append(_finding("error", "active-conflict", f"{r['a']} and {r['b']} are marked as conflicting and both are active; supersede or retire one", [r["a"], r["b"]]))
        active = rows(conn, """MATCH (d:Decision {state: 'active'}) OPTIONAL MATCH (d)-[:ANCHORED_TO]->(p:Path)
                               RETURN d.id AS id, d.title AS title, d.choice AS choice, d.rationale AS why,
                                      d.severity AS severity, d.checks AS checks, count(p) AS anchors""")
    findings.extend(contradictions(active))
    findings.extend(_duplicates(active))
    for d in active:
        if not d["anchors"] and not d["checks"]:
            findings.append(_finding("warning", "unverifiable", f"{d['id']} has no anchors and no checks, so nothing can tell when it stops being true", [d["id"]]))
        elif d["severity"] == "hard" and not d["checks"]:
            findings.append(_finding("info", "hard-without-checks", f"{d['id']} is hard but has no checks; only drift protects it", [d["id"]]))
    return active


# --------------------------------------------------------------------------- impact
def impact(root: Path, did: str) -> dict:
    with open_vault(Path(root), read_only=True) as conn:
        me = rows(conn, "MATCH (d:Decision {id: $id}) RETURN d.id AS id, d.title AS title, d.state AS state", {"id": did})
        if not me:
            raise ValueError(f"unknown decision {did}")
        down = rows(conn, """MATCH path = (x:Decision)-[:DEPENDS_ON*1..10]->(d:Decision {id: $id})
                             WITH x, min(length(path)) AS hops
                             OPTIONAL MATCH (x)-[:ANCHORED_TO]->(p:Path)
                             RETURN x.id AS id, x.title AS title, x.state AS state, x.severity AS severity,
                                    hops, collect(DISTINCT p.path) AS governs ORDER BY hops, id""", {"id": did})
        up = rows(conn, """MATCH path = (d:Decision {id: $id})-[:DEPENDS_ON*1..10]->(x:Decision)
                           RETURN x.id AS id, x.title AS title, min(length(path)) AS hops ORDER BY hops""", {"id": did})
        own = rows(conn, "MATCH (d:Decision {id: $id})-[:ANCHORED_TO]->(p:Path) RETURN DISTINCT p.path AS path", {"id": did})
    files = sorted({p["path"] for p in own} | {f for x in down for f in x["governs"]})
    return {"decision": me[0], "downstream": down, "builds_on": up, "files_affected": files,
            "summary": f"Changing {did} touches {len(down)} downstream decision(s) and {len(files)} governed path(s)."}


# --------------------------------------------------------------------------- history
def history(root: Path, did: str) -> dict:
    root = Path(root)
    with open_vault(root, read_only=True) as conn:
        me = rows(conn, """MATCH (d:Decision {id: $id}) RETURN d.id AS id, d.title AS title, d.state AS state,
                           d.recorded_at AS recorded_at, d.author AS author, d.source AS source,
                           d.reviewed_at AS reviewed_at, d.review_note AS review_note,
                           d.retired_at AS retired_at, d.retired_reason AS retired_reason, d.name AS note""", {"id": did})
        if not me:
            raise ValueError(f"unknown decision {did}")
        older = rows(conn, """MATCH p = (d:Decision {id: $id})-[:SUPERSEDES*1..20]->(o:Decision)
                              WITH o, length(p) AS depth, last(relationships(p)) AS r
                              RETURN o.id AS id, o.title AS title, r.reason AS reason, r.at AS at, depth ORDER BY depth""", {"id": did})
        newer = rows(conn, """MATCH p = (n:Decision)-[:SUPERSEDES*1..20]->(d:Decision {id: $id})
                              WITH n, length(p) AS depth, head(relationships(p)) AS r
                              RETURN n.id AS id, n.title AS title, n.state AS state, r.reason AS reason, r.at AS at, depth ORDER BY depth""", {"id": did})
    d = me[0]
    note = f"{VAULT_DIR}/Decision/{d['note']}.md"
    events = [{"at": d["recorded_at"], "event": "recorded", "detail": f"by {d['author'] or 'unknown'}" + (f", source: {d['source']}" if d["source"] else "")}]
    if d["reviewed_at"]:
        events.append({"at": d["reviewed_at"], "event": "confirmed after drift", "detail": d["review_note"] or ""})
    for n in newer[:1]:
        events.append({"at": n["at"], "event": f"superseded by {n['id']}", "detail": n["reason"] or ""})
    if d["retired_at"]:
        events.append({"at": d["retired_at"], "event": "retired", "detail": d["retired_reason"] or ""})
    events.sort(key=lambda e: e["at"] or "")
    return {"decision": {k: d[k] for k in ("id", "title", "state")}, "timeline": events,
            "replaced": older, "replaced_by": newer, "note_commits": gitops.file_log(root, note)}


# --------------------------------------------------------------------------- migrate
def _symbol_in(root: Path, path: str, symbol: str) -> bool:
    return anc.fingerprint(root, anc.Anchor(path, symbol))[0] in ("symbol", "file")


def migrations(root: Path) -> list[dict]:
    """Proposed new locations for anchors whose file or symbol is gone."""
    root = Path(root)
    with open_vault(root, read_only=True) as conn:
        anchors = rows(conn, """MATCH (d:Decision {state: 'active'})-[a:ANCHORED_TO]->(p:Path)
                                RETURN d.id AS id, p.path AS path, a.symbol AS symbol,
                                       coalesce(d.reviewed_commit, d.recorded_commit) AS since""")
    renames = gitops.renames(root)
    out = []
    candidates_cache: dict = {}
    for a in anchors:
        sym = a["symbol"] or ""
        kind, _ = anc.fingerprint(root, anc.Anchor(a["path"], sym))
        if kind != "missing":
            continue
        new, how = None, ""
        if not (root / a["path"]).exists():
            new = renames.get(a["path"])
            if new and (root / new).exists():
                how = "git rename"
                if sym and not _symbol_in(root, new, sym):
                    new, how = None, ""
        if new is None and sym:
            suffix = Path(a["path"]).suffix
            if suffix not in candidates_cache:
                candidates_cache[suffix] = [p.relative_to(root).as_posix() for p in root.rglob(f"*{suffix}")
                                            if not set(p.relative_to(root).parts) & {".git", VAULT_DIR, "node_modules", ".venv", "venv"}]
            hits = [c for c in candidates_cache[suffix] if c != a["path"] and _symbol_in(root, c, sym)]
            if len(hits) == 1:
                new, how = hits[0], f"symbol {sym} found there"
        out.append({"id": a["id"], "from": f"{a['path']}#{sym}" if sym else a["path"],
                    "to": (f"{new}#{sym}" if sym else new) if new else None, "how": how or "no candidate found"})
    return out


def apply_migrations(root: Path, moves: list[dict]) -> list[dict]:
    root = Path(root)
    done = []
    with open_vault(root) as conn:
        for m in moves:
            if not m["to"]:
                continue
            old = anc.Anchor.parse(m["from"])
            new = anc.Anchor.parse(m["to"])
            kind, h = anc.fingerprint(root, new)
            conn.autocommit = False
            try:
                conn.execute("""MATCH (d:Decision {id: $id})-[a:ANCHORED_TO]->(p:Path {path: $old})
                                WHERE a.symbol = $sym DELETE a""", {"id": m["id"], "old": old.path, "sym": old.symbol})
                conn.execute("""MATCH (d:Decision {id: $id})
                                MERGE (p:Path {name: $path}) ON CREATE SET p.path = $path, p.kind = 'file'
                                CREATE (d)-[:ANCHORED_TO {symbol: $sym, hash: $h, anchor_kind: $kind, migrated_from: $from}]->(p)""",
                             {"id": m["id"], "path": new.path, "sym": new.symbol, "h": h, "kind": kind, "from": m["from"]})
                conn.commit()
                done.append(m)
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.autocommit = True
    return done


_ = (math, lang)  # kept importable for callers that extend doctor


# --------------------------------------------------------------------------- upgrade
def upgrade(root: Path, apply: bool = False) -> list[dict]:
    """After a because. upgrade changes how code is fingerprinted, re-record the hashes of anchors
    whose code did NOT change (the old scheme still matches). Real drift is left alone."""
    root = Path(root)
    out = []
    with open_vault(root, read_only=not apply) as conn:
        for a in rows(conn, """MATCH (d:Decision {state: 'active'})-[a:ANCHORED_TO]->(p:Path)
                               RETURN d.id AS id, p.path AS path, a.symbol AS symbol, a.hash AS hash"""):
            if not a["hash"]:
                continue
            anchor = anc.Anchor(a["path"], a["symbol"] or "")
            kind, h = anc.fingerprint(root, anchor)
            if kind in ("file", "symbol") and h != a["hash"] and a["hash"] in anc.legacy_fingerprints(root, anchor):
                out.append({"id": a["id"], "anchor": str(anchor)})
                if apply:
                    conn.execute("""MATCH (d:Decision {id: $id})-[x:ANCHORED_TO]->(p:Path {path: $path})
                                    WHERE x.symbol = $symbol SET x.hash = $h""",
                                 {"id": a["id"], "path": a["path"], "symbol": a["symbol"] or "", "h": h})
    return out


# --------------------------------------------------------------------------- contradictions
_OPPOSITE = {"absent": "present", "present": "absent", "calls": "never-calls", "never-calls": "calls"}


def _claims(checks: list[str]):
    """(family, subject, polarity-or-value) for checks that can contradict each other."""
    for c in checks or []:
        m = re.match(r"^\s*(absent|present)\s*:\s*(.+?)\s+in\s+(\S+)\s*$", c)
        if m:
            yield ("text", m.group(2)), m.group(1), c
            continue
        m = re.match(r"^\s*(calls|never-calls)\s*:\s*(\S+)\s+in\s+(\S+)\s*$", c)
        if m:
            yield ("call", m.group(2)), m.group(1), c
            continue
        m = re.match(r"^\s*value\s*:\s*([\w.]+)\s*==\s*(.+?)\s+in\s+(\S+)\s*$", c)
        if m:
            yield ("value", m.group(1) + "@" + m.group(3)), "==" + m.group(2).replace(" ", ""), c
            continue
        m = re.match(r"^\s*config\s*:\s*(\S+)\s+(exists|absent)\s+in\s+(\S+)\s*$", c)
        if m:
            yield ("config", m.group(1) + "@" + m.group(3)), m.group(2), c


def contradictions(decisions: list[dict], new: dict | None = None) -> list[dict]:
    """Rules that cannot both hold: the same pattern required and banned, the same call required
    and forbidden, the same constant pinned to two values, the same key required and banned.
    With `new`, only contradictions involving that (not yet recorded) decision are reported."""
    claims: dict = {}
    for d in decisions + ([new] if new else []):
        for key, pol, c in _claims(d.get("checks") or []):
            claims.setdefault(key, []).append((pol, d["id"], c))
    out = []
    for (family, subject), cs in claims.items():
        pols = {p for p, _, _ in cs}
        clash = (family in ("text", "call", "config") and any(_OPPOSITE.get(p) in pols for p in pols)) or \
                (family == "value" and len(pols) > 1)
        if not clash:
            continue
        ids = sorted({i for _, i, _ in cs})
        if new and new["id"] not in ids:
            continue
        what = {"text": f"/{subject}/ is required by one decision and banned by another",
                "call": f"calling {subject} is required by one decision and forbidden by another",
                "value": f"{subject.split('@')[0]} is pinned to different values",
                "config": f"{subject.split('@')[0]} is required by one decision and banned by another"}[family]
        out.append(_finding("error", "contradicting-checks", f"{what}: {', '.join(ids)}", ids))
    return out


def _duplicates(active: list[dict], threshold: float = 0.62) -> list[dict]:
    """Near-duplicate decisions via the vector index: each decision asks for its nearest
    neighbours instead of being compared with every other one."""
    if len(active) < 2:
        return []
    import relate
    vecs = {d["id"]: embed(f"{d['title']}. {d['choice']}. {d['why']}") for d in active}
    dim = len(next(iter(vecs.values())))
    mem = relate.connect(":memory:")
    out, seen = [], set()
    try:
        mem.execute(f"CREATE VECTOR INDEX dv IF NOT EXISTS FOR (x:D) ON (x.v) OPTIONS {{indexConfig: {{`vector.dimensions`: {dim}}}}}")
        mem.execute(f"UNWIND $ds AS d CREATE (x:D {{id: d.id}}) SET x.v = vector(d.v, {dim}, FLOAT32)",
                    {"ds": [{"id": i, "v": v} for i, v in vecs.items()]})
        for i, v in vecs.items():
            for r in mem.execute("""MATCH (x:D) SEARCH x IN (VECTOR INDEX dv FOR $q LIMIT 4) SCORE AS score
                                    RETURN x.id AS id, score""", {"q": v}).fetchall():
                r = dict(r)
                j, s = r["id"], 2 * float(r["score"]) - 1
                pair = tuple(sorted((i, j)))
                if j != i and s >= threshold and pair not in seen:
                    seen.add(pair)
                    out.append(_finding("warning", "possible-duplicate",
                                        f"{pair[0]} and {pair[1]} read alike (similarity {s:.2f}); merge or supersede one", list(pair)))
    finally:
        mem.close()
    return out
