"""Capture decisions where they already happen: in commit messages.

Any agent (or person) can add trailers to a commit; `because mine` turns them into
decisions anchored to the files that commit touched:

    Decision: Retry card charges with full-jitter backoff
    Why: fixed 1s retries synchronised clients and overloaded the gateway (INC-88)
    Rejected: fixed 1s sleep -- synchronised retries caused a thundering herd
    Rejected: no retries -- 2% of charges time out transiently
    Check: present: idempotency_key in src/payments/*.py
    Anchor: src/payments/retry.py#charge_with_retry
    Topic: payments
    Severity: hard

Only `Decision:` and `Why:` are required. Mining is idempotent: a commit is mined once.
"""
from __future__ import annotations

from pathlib import Path

from . import gitops, model
from .vault import open_vault, rows

_KEYS = ("decision", "why", "because", "rejected", "check", "anchor", "topic", "severity", "kind",
         "supersedes")


def parse_trailers(body: str) -> dict:
    out: dict = {"rejected": [], "check": [], "anchor": [], "topic": []}
    for line in body.splitlines():
        key, sep, value = line.partition(":")
        k = key.strip().lower()
        if not sep or k not in _KEYS:
            continue
        value = value.strip()
        if k == "rejected":
            text, _, reason = value.partition("--")
            out["rejected"].append({"text": text.strip(), "reason": reason.strip() or "rejected"})
        elif k in ("check", "anchor", "topic"):
            out[k].append(value)
        elif k == "because":
            out["why"] = value
        else:
            out[k] = value
    return out


def mine(root: Path, since: str = "") -> list[dict]:
    root = Path(root)
    with open_vault(root, read_only=True) as conn:
        done = {r["s"] for r in rows(conn, "MATCH (d:Decision) WHERE d.source STARTS WITH 'commit '"
                                           " RETURN d.source AS s")}
    created = []
    for c in gitops.log_with_trailers(root, since):
        src = f"commit {c['sha']}"
        if src in done:
            continue
        t = parse_trailers(c["body"])
        if not t.get("decision") or not t.get("why"):
            continue
        anchors = t["anchor"] or [f for f in c["files"]
                                  if (root / f).exists() and not f.startswith(".because/")]
        nd = model.NewDecision(
            title=t["decision"], choice=t["decision"], rationale=t["why"],
            kind=t.get("kind", "decision"), severity=t.get("severity", "soft"),
            anchors=[a for a in anchors if (root / a.split("#")[0]).exists()],
            checks=t["check"], rejected=t["rejected"], topics=t["topic"],
            source=src, author=c["author"], agent=t.get("agent", ""))  # `Agent: <name>` trailer marks a proposal
        res = model.record(root, nd, supersedes=t.get("supersedes", ""))
        created.append(res)
    return created
