"""Pack the example projects (code + decision vault) into site/demos/ for the website.

    python scripts/build_site_demo.py

Each demo also names one "bad commit" the site can simulate, so visitors can watch
a decision break and the risk spread through the graph.
"""
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "site" / "demos"
SKIP_PARTS = {".relate", "__pycache__"}

DEMOS = [
    {"id": "payments-api", "title": "Payments API", "stack": "Python",
     "breakage": {"label": "Simulate the “simplify retry” commit", "file": "src/payments/retry.py",
                  "edits": [["delay = backoff_delay(attempt)", "delay = 1"], ["time.sleep(delay)", "time.sleep(1)"]]}},
    {"id": "web-app", "title": "Web app", "stack": "TypeScript and React",
     "breakage": {"label": "Simulate “read the token in the component”", "file": "src/components/OrderList.tsx",
                  "edits": [["  useEffect(() => { void refresh(); }, [refresh]);",
                             "  useEffect(() => { void refresh(); }, [refresh]);\n  const token = localStorage.getItem(\"token\");"]]}},
    {"id": "infra", "title": "Infrastructure", "stack": "Terraform, Docker and Kubernetes",
     "breakage": {"label": "Simulate “add an AWS key to the deploy job”", "file": ".github/workflows/deploy.yml",
                  "edits": [["      - run: ./scripts/deploy.sh",
                             "      - run: ./scripts/deploy.sh\n        env:\n          AWS_SECRET_ACCESS_KEY: ${{ secrets.AWS_SECRET_ACCESS_KEY }}"]]}},
]

OUT.mkdir(parents=True, exist_ok=True)
for demo in DEMOS:
    src = REPO / "examples" / demo["id"]
    files = {}
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if not p.is_file() or set(rel.parts) & SKIP_PARTS or p.name in ("index.md", "log.md") or p.name.startswith(".relate"):
            continue
        files[rel.as_posix()] = p.read_text(encoding="utf-8")
    b = demo["breakage"]
    for old, _ in b["edits"]:
        assert old in files[b["file"]], f"{demo['id']}: breakage text not found in {b['file']}"
    (OUT / f"{demo['id']}.json").write_text(json.dumps({"name": demo["id"], "files": files, "breakage": b}))
    print(f"{demo['id']}: {len(files)} files")
(OUT / "index.json").write_text(json.dumps([{k: d[k] for k in ("id", "title", "stack")} for d in DEMOS], indent=1))
old = REPO / "site" / "demo.json"
if old.exists():
    old.unlink()
