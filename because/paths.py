"""Keep every file because. reads inside the repository.

Decision notes are repository content that anyone with commit access (or a pull request) can
write. A note must not be able to make because. read, fingerprint or report on files outside
the repo: no absolute paths, no `..`, no drive letters, and no symlinks that lead out.
"""
from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath

MAX_FILE_BYTES = int(os.environ.get("BECAUSE_MAX_FILE_BYTES", 2_000_000))
_DRIVE = re.compile(r"^[A-Za-z]:")


class UnsafePath(ValueError):
    pass


def problem(rel: str, *, glob: bool = False) -> str | None:
    """Why `rel` may not be used as a repo-relative path (or glob), or None if it is fine."""
    if not rel or not rel.strip():
        return "empty path"
    if "\x00" in rel:
        return f"{rel!r} contains a NUL byte"
    if rel.startswith(("/", "\\", "~")) or _DRIVE.match(rel) or rel.startswith("\\\\"):
        return f"{rel!r} is absolute; paths must be relative to the repository root"
    parts = PurePosixPath(rel.replace("\\", "/")).parts
    if ".." in parts:
        return f"{rel!r} climbs out of the repository with '..'"
    if glob and any(p.startswith("**") and p != "**" for p in parts):
        return f"{rel!r} has a malformed '**' segment"
    return None


_ROOTS: dict = {}


def inside(root: Path, p: Path) -> bool:
    """True if `p`, with every symlink resolved, is the repository root or below it."""
    key = str(root)
    real_root = _ROOTS.get(key)
    if real_root is None:
        real_root = _ROOTS[key] = os.path.realpath(key)
    real = os.path.realpath(str(p))
    return real == real_root or real.startswith(real_root.rstrip(os.sep) + os.sep)


def resolve(root: Path, rel: str) -> Path:
    """The file `rel` names, guaranteed to stay inside `root` (raises UnsafePath otherwise)."""
    why = problem(rel)
    if why:
        raise UnsafePath(why)
    target = Path(root) / rel.replace("\\", "/")
    if (target.exists() or target.is_symlink()) and not inside(root, target):
        raise UnsafePath(f"{rel!r} is a symlink that leads outside the repository")
    return target


def read_text(path: Path) -> str | None:
    """File text, or None if the file is too large to scan."""
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None
    except OSError:
        return None
    return path.read_text(encoding="utf-8", errors="replace")
