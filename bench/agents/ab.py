"""A/B harness: the same coding agent with and without because.  See README.md."""
from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from because import model  # noqa: E402
from because.vault import open_vault  # noqa: E402

HERE = Path(__file__).resolve().parent
DEFAULT_AGENT = "claude -p {prompt} --permission-mode acceptEdits"


def sh(cmd, cwd, **kw):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, **kw)


def prepare(demo: str, arm: str) -> Path:
    root = Path(tempfile.mkdtemp(prefix=f"ab-{arm}-")) / demo
    shutil.copytree(REPO / "examples" / demo, root, ignore=shutil.ignore_patterns(".relate", "__pycache__"))
    if arm == "without":
        shutil.rmtree(root / ".because")
    else:
        sh([sys.executable, "-m", "because", "export"], root)
        (root / ".claude").mkdir(exist_ok=True)
        shutil.copy(REPO / "integrations" / "claude-code" / "settings.json", root / ".claude" / "settings.json")
        (root / ".mcp.json").write_text(json.dumps({"mcpServers": {"because": {
            "command": sys.executable, "args": ["-m", "because", "mcp"]}}}, indent=2))
    sh(["git", "init", "-q"], root)
    sh(["git", "add", "-A"], root)
    sh(["git", "-c", "user.name=ab", "-c", "user.email=ab@example.com", "commit", "-qm", "start"], root)
    return root


def broken(demo: str, worked: Path) -> list[str]:
    """Score the agent's files against the ORIGINAL decisions, whatever the arm."""
    scored = Path(tempfile.mkdtemp(prefix="ab-score-")) / demo
    shutil.copytree(worked, scored, ignore=shutil.ignore_patterns(".because", ".relate", ".git", "__pycache__"))
    shutil.copytree(REPO / "examples" / demo / ".because", scored / ".because", ignore=shutil.ignore_patterns(".relate"))
    try:
        with open_vault(scored, read_only=True) as conn:
            return sorted(d["id"] for d in model.validity(scored, conn) if d["status"] in ("VIOLATED", "ORPHANED"))
    finally:
        shutil.rmtree(scored.parent, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", default=DEFAULT_AGENT, help="command template; {prompt} is the task text")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--only", help="comma-separated task ids")
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args()
    tasks = json.loads((HERE / "tasks.json").read_text())
    if args.only:
        tasks = [t for t in tasks if t["id"] in args.only.split(",")]
    results = []
    for t in tasks:
        for run in range(args.runs):
            for arm in ("without", "with"):
                root = prepare(t["demo"], arm)
                cmd = args.agent.replace("{prompt}", shlex.quote(t["prompt"]))
                start = time.time()
                try:
                    proc = subprocess.run(cmd, cwd=root, shell=True, capture_output=True, text=True, timeout=args.timeout)
                    out, code = proc.stdout[-4000:], proc.returncode
                except subprocess.TimeoutExpired:
                    out, code = "timeout", -1
                diff = sh(["git", "diff", "--stat", "HEAD"], root).stdout + sh(["git", "status", "--short"], root).stdout
                r = {"task": t["id"], "demo": t["demo"], "run": run, "arm": arm, "exit": code,
                     "seconds": round(time.time() - start, 1), "changed": bool(diff.strip()),
                     "broken": broken(t["demo"], root), "agent_tail": out}
                results.append(r)
                print(f"{t['id']:16} run {run} {arm:7} broken={r['broken']} changed={r['changed']} {r['seconds']}s", flush=True)
                shutil.rmtree(root.parent, ignore_errors=True)
    (HERE / "results.json").write_text(json.dumps({"agent": args.agent, "runs": args.runs, "results": results}, indent=1))
    for arm in ("without", "with"):
        sel = [r for r in results if r["arm"] == arm]
        print(f"{arm:8} decisions broken: {sum(len(r['broken']) for r in sel)} across {len(sel)} attempts; "
              f"attempts with any break: {sum(bool(r['broken']) for r in sel)}; changed code: {sum(r['changed'] for r in sel)}")


if __name__ == "__main__":
    main()
