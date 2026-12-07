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


def file_log(root: Path, path: str, limit: int = 10) -> list[str]:
    """Commits that changed a file (following renames): who edited a decision note, and when."""
    out = _git(root, "log", f"-{limit}", "--follow", "--format=%h %ad %an: %s", "--date=short", "--", path)
    return [l for l in out.splitlines() if l]


def renames(root: Path) -> dict[str, str]:
    """old path -> newest path, from every rename git detected in history (and the working tree)."""
    mapping: dict[str, str] = {}
    log = _git(root, "log", "--reverse", "-M", "--diff-filter=R", "--name-status", "--format=")
    staged = _git(root, "diff", "-M", "--name-status", "--diff-filter=R", "HEAD")
    for line in (log + "\n" + staged).splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and parts[0].startswith("R"):
            old, new = parts[1], parts[2]
            for k, v in list(mapping.items()):
                if v == old:
                    mapping[k] = new
            mapping[old] = new
    return mapping


def diff_excerpt(root: Path, commit: str, path: str, max_lines: int = 8,
                 lines: tuple[int, int] | None = None) -> list[str]:
    """The changed lines in `path` since `commit` (working tree included), for drift evidence.
    With `lines` (the symbol's current line range), only hunks touching that range are shown."""
    if not commit:
        return []
    import re
    out = _git(root, "diff", "-U0", "--no-color", commit, "--", path)
    keep, picked = lines is None, []
    for ln in out.splitlines():
        if ln.startswith("@@"):
            if lines is not None:
                m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", ln)
                if m:
                    start = int(m.group(1)); count = int(m.group(2) or 1)
                    end = start + max(count, 1) - 1
                    keep = not (end < lines[0] or start > lines[1])
            continue
        if keep and ln[:1] in "+-" and not ln.startswith(("+++", "---")) and ln[1:].strip():
            picked.append(ln[:140])
    return picked[:max_lines] + ([f"... {len(picked) - max_lines} more changed lines"] if len(picked) > max_lines else [])


def commits_mentioning(root: Path, commit: str, path: str, token: str, since_time: str = "") -> list[str]:
    """Commits since `commit` that touched `path` and name `token` (a decision id) in their message:
    the change was made on purpose, with the decision in view."""
    rng = [f"{commit}..HEAD"] if commit else ([f"--since={since_time}"] if since_time else [])
    if not rng:
        return []
    out = _git(root, "log", "--format=%h %an: %s", "--grep", token, "-F", *rng, "--", path)
    return [ln for ln in out.splitlines() if ln]
