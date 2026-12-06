"""Executable checks: the part of a decision a machine can verify.

A check is one line of a tiny language, stored in the decision's frontmatter:

    absent: print\\(  in src/**/*.py        # nobody uses print() in src
    present: structlog  in src/**/*.py      # structlog is actually used
    exists: src/payments/idempotency.py     # the file the decision relies on
    missing: src/legacy_retry.py            # the thing we removed stays removed

Patterns are Python regular expressions. Globs are relative to the repo root.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

_CHECK = re.compile(r"^\s*(absent|present)\s*:\s*(.+?)\s+in\s+(\S+)\s*$")
_PATH = re.compile(r"^\s*(exists|missing)\s*:\s*(\S+)\s*$")
_SKIP = {".git", ".because", "node_modules", ".venv", "venv", "__pycache__", "dist", "build"}


@dataclass
class CheckResult:
    check: str
    ok: bool
    evidence: list[str] = field(default_factory=list)


def validate(check: str) -> str | None:
    """Return an error message if `check` is not valid syntax, else None."""
    m = _CHECK.match(check)
    if m:
        try:
            re.compile(m.group(2))
        except re.error as e:
            return f"bad regex in {check!r}: {e}"
        return None
    if _PATH.match(check):
        return None
    return (f"can't parse check {check!r}. Use 'absent: <regex> in <glob>', "
            "'present: <regex> in <glob>', 'exists: <path>' or 'missing: <path>'.")


def _files(root: Path, glob: str):
    for p in sorted(root.glob(glob)):
        if p.is_file() and not (set(p.relative_to(root).parts) & _SKIP):
            yield p


def run(root: Path, check: str, max_evidence: int = 3) -> CheckResult:
    root = Path(root)
    m = _PATH.match(check)
    if m:
        kind, path = m.groups()
        exists = (root / path).exists()
        ok = exists if kind == "exists" else not exists
        return CheckResult(check, ok, [] if ok else [f"{path} {'is missing' if kind == 'exists' else 'exists'}"])
    m = _CHECK.match(check)
    if not m:
        return CheckResult(check, False, [validate(check) or "unparseable"])
    kind, pattern, glob = m.groups()
    rx = re.compile(pattern)
    hits = []
    for f in _files(root, glob):
        for n, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if rx.search(line):
                hits.append(f"{f.relative_to(root).as_posix()}:{n}: {line.strip()[:100]}")
                if kind == "present" or len(hits) >= max_evidence:
                    break
        if hits and kind == "present":
            break
        if len(hits) >= max_evidence:
            break
    if kind == "absent":
        return CheckResult(check, not hits, hits)
    return CheckResult(check, bool(hits), [] if hits else [f"no match for /{pattern}/ in {glob}"])
