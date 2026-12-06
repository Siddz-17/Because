"""Thin wrappers over the git CLI. Git already stores history; we don't copy it."""
from __future__ import annotations

import subprocess
from pathlib import Path


def _git(root: Path, *args: str) -> str:
    try:
        out = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=20)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def head(root: Path) -> str:
    return _git(root, "rev-parse", "--short", "HEAD")


def user(root: Path) -> str:
    return _git(root, "config", "user.name") or "unknown"


def commits_since(root: Path, commit: str, path: str, since_time: str = "", limit: int = 5) -> list[str]:
    """Commits that touched `path` after the decision was recorded: who moved the code.
    Uses the recorded commit when there is one, else the recorded timestamp."""
    if commit:
        rng = [f"{commit}..HEAD"]
    elif since_time:
        rng = [f"--since={since_time}"]
    else:
        return []
    out = _git(root, "log", f"-{limit}", "--format=%h %an: %s", *rng, "--", path)
    return [l for l in out.splitlines() if l]


def log_with_trailers(root: Path, since: str = "") -> list[dict]:
    """Commits whose message carries Because trailers, oldest first."""
    rng = [f"{since}..HEAD"] if since else []
    raw = _git(root, "log", "--reverse", "--format=%h%x1f%an%x1f%B%x1e", *rng)
    commits = []
    for chunk in raw.split("\x1e"):
        chunk = chunk.strip()
        if not chunk:
            continue
        sha, author, body = (chunk.split("\x1f") + ["", ""])[:3]
        if "Decision:" not in body:
            continue
        files = _git(root, "show", "--name-only", "--format=", sha).splitlines()
        commits.append({"sha": sha, "author": author, "body": body, "files": [f for f in files if f]})
    return commits
