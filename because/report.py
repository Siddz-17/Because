"""A single-file HTML view of the decision graph, coloured by live validity."""
from __future__ import annotations

import html
import json
from pathlib import Path

from . import model
from .vault import open_vault, rows

_COLORS = {"VALID": "#2f9e44", "DRIFTED": "#f08c00", "AT_RISK": "#e8590c",
           "ORPHANED": "#862e9c", "VIOLATED": "#e03131", "superseded": "#adb5bd",
           "retired": "#ced4da"}

_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Because: decision graph</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<script>__VIS__</script>
<style>
 body{font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif;margin:0;color:#212529;background:#f8f9fa}
 header{padding:16px 24px;background:#fff;border-bottom:1px solid #dee2e6}
 h1{font-size:20px;margin:0 0 4px} .sub{color:#868e96}
 .wrap{display:grid;grid-template-columns:1.3fr 1fr;gap:16px;padding:16px 24px}
 #graph{height:640px;background:#fff;border:1px solid #dee2e6;border-radius:8px}
 .card{background:#fff;border:1px solid #dee2e6;border-radius:8px;padding:12px 14px;margin-bottom:10px}
 .pill{display:inline-block;padding:1px 8px;border-radius:99px;color:#fff;font-size:12px;font-weight:600}
 .muted{color:#868e96;font-size:12px} ul{margin:6px 0 0 18px;padding:0}
 .legend span{margin-right:12px} .side{max-height:640px;overflow:auto}
 @media (max-width:900px){.wrap{grid-template-columns:1fr}}
</style></head><body>
<header><h1>Decision graph: __REPO__</h1>
<div class="sub">__SUMMARY__</div>
<div class="legend muted">__LEGEND__</div></header>
<div class="wrap"><div id="graph"></div><div class="side">__CARDS__</div></div>
<script>
const data = __DATA__;
new vis.Network(document.getElementById('graph'),
  {nodes: new vis.DataSet(data.nodes), edges: new vis.DataSet(data.edges)},
  {physics:{solver:'forceAtlas2Based',stabilization:{iterations:250}},
   nodes:{font:{size:13}}, edges:{arrows:'to',font:{size:10,align:'middle'},color:'#adb5bd'}});
</script></body></html>"""


def build(root: Path, out: Path) -> Path:
    root = Path(root)
    with open_vault(root, read_only=True) as conn:
        judged = {d["id"]: d for d in model.validity(root, conn)}
        every = model.load(conn, include_inactive=True)
        edges = rows(conn, """
            MATCH (a)-[r]->(b) WHERE NOT a:Meta
            RETURN coalesce(a.id, a.name) AS src, labels(a)[0] AS src_label, type(r) AS type,
                   coalesce(b.id, b.name) AS dst, labels(b)[0] AS dst_label,
                   b.path AS dst_path, b.text AS dst_text""")
    nodes, seen = [], set()

    def add(nid, label, group, color, title, shape="dot", size=14):
        if nid not in seen:
            seen.add(nid)
            nodes.append({"id": nid, "label": label, "group": group, "color": color,
                          "title": title, "shape": shape, "size": size})

    for d in every:
        status = judged[d["id"]]["status"] if d["id"] in judged else d["state"]
        add(d["id"], f"{d['id']}\n{d['title'][:34]}", "Decision", _COLORS.get(status, "#495057"),
            f"{d['title']} [{status}]", shape="box")
    for e in edges:
        if e["dst_label"] == "Path":
            add(e["dst"], e["dst_path"], "Path", "#4dabf7", e["dst_path"], "dot", 10)
        elif e["dst_label"] == "Alternative":
            add(e["dst"], "rejected: " + (e["dst_text"] or "")[:30], "Alternative", "#ffc9c9",
                e["dst_text"] or "", "ellipse")
        elif e["dst_label"] == "Topic":
            add(e["dst"], "#" + e["dst"], "Topic", "#e9ecef", e["dst"], "diamond", 8)
    vis_edges = [{"from": e["src"], "to": e["dst"],
                  "label": e["type"].lower().replace("_", " ") if e["type"] != "ABOUT" else "",
                  "dashes": e["type"] in ("REJECTED", "ABOUT")}
                 for e in edges if e["src"] in seen and e["dst"] in seen]

    cards = []
    for d in sorted(judged.values(), key=lambda d: (model._RANK[d["status"]], d["id"])):
        rej = "".join(f"<li>rejected <b>{html.escape(r['text'])}</b>: {html.escape(r['reason'])}</li>"
                      for r in d["rejected"])
        why = "".join(f"<li>{html.escape(r)}</li>" for r in d["reasons"])
        cards.append(
            f"<div class='card'><span class='pill' style='background:{_COLORS[d['status']]}'>"
            f"{d['status']}</span> <b>{d['id']}</b> {html.escape(d['title'])}"
            f"<div class='muted'>{d['kind']} / {d['severity']} / {html.escape(d.get('source') or '')}</div>"
            f"<div><b>Choice:</b> {html.escape(d['choice'])}</div>"
            f"<div><b>Why:</b> {html.escape(d['rationale'])}</div><ul>{rej}{why}</ul></div>")
    counts = {}
    for d in judged.values():
        counts[d["status"]] = counts.get(d["status"], 0) + 1
    summary = f"{len(judged)} active decisions: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items()))
    legend = "".join(f"<span style='color:{c}'>&#9632; {k}</span>" for k, c in _COLORS.items())
    page = (_PAGE.replace("__REPO__", html.escape(root.name)).replace("__SUMMARY__", summary)
            .replace("__LEGEND__", legend).replace("__CARDS__", "".join(cards))
            .replace("__DATA__", json.dumps({"nodes": nodes, "edges": vis_edges})))
    # vis-network (MIT) is inlined so the report works offline and from file://
    page = page.replace("__VIS__", (Path(__file__).parent / "static" / "vis-network.min.js").read_text())
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out
