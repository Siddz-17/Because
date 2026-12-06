"""Inspect a Because decision vault with Relate alone: no Because code involved.

    pip install relate-db
    python scripts/inspect_store.py                              # the demo vault
    python scripts/inspect_store.py .because                     # this repo's own vault
    python scripts/inspect_store.py <vault> "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n"

The vault is a Relate directory store using the Markdown codec. Only the notes
are committed, so the first open must be writable and must name the codec; Relate
then records it in .relate/manifest.json and later opens need nothing.
"""
import json
import os
import sys
from pathlib import Path

import relate

vault = Path(sys.argv[1] if len(sys.argv) > 1 else
             Path(__file__).resolve().parent.parent / "examples" / "payments-api" / ".because")
if not (vault / ".relate" / "manifest.json").exists():
    os.environ["RELATE_SNAPSHOT_FORMAT"] = "markdown"   # same as the CLI's --snapshot-format markdown
    relate.connect(str(vault)).close()                  # first open rebuilds engine state from the notes
    os.environ.pop("RELATE_SNAPSHOT_FORMAT")

conn = relate.connect(str(vault), read_only=True)
queries = {
    "Nodes by label": "MATCH (n) WHERE NOT n:Meta RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label",
    "Relationships by type": "MATCH (a)-[r]->(b) WHERE NOT a:Meta RETURN type(r) AS type, count(*) AS n ORDER BY type",
    "Which decisions govern src/payments/retry.py, and what did they reject?": """
        MATCH (d:Decision {state: 'active'})-[:ANCHORED_TO]->(p:Path)
        WHERE 'src/payments/retry.py' = p.path OR 'src/payments/retry.py' STARTS WITH p.path + '/'
        WITH DISTINCT d
        OPTIONAL MATCH (d)-[:REJECTED]->(a:Alternative)
        RETURN d.id AS id, d.title AS decision, collect(DISTINCT a.text + ' (' + a.reason + ')') AS rejected""",
    "Supersession history": """
        MATCH (new:Decision)-[s:SUPERSEDES]->(old:Decision)
        RETURN new.title AS now, old.title AS was, s.reason AS because""",
    "What is built on the retry decision (any depth)?": """
        MATCH path = (d:Decision)-[:DEPENDS_ON*1..6]->(r:Decision)
        WHERE r.title STARTS WITH 'Retry charges'
        RETURN d.title AS decision, min(length(path)) AS hops ORDER BY hops, decision""",
}
if len(sys.argv) > 2:
    queries = {"Your query": sys.argv[2]}
for title, q in queries.items():
    print(f"\n## {title}")
    print(json.dumps([dict(r) for r in conn.execute(q).fetchall()], indent=1, default=str))
conn.close()
