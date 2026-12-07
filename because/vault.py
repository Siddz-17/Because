"""The decision vault: a Relate directory store using the Markdown codec.

Every node is a note on disk:

    .because/Decision/D-0003 Retry payments with jittered backoff.md
    .because/Alternative/D-0003 alt1 Fixed 1s sleep between retries.md
    .because/Path/src/payments/retry.py.md
    .because/Topic/payments.md

Frontmatter holds properties and outgoing relationships as [[links]]. So the
vault is readable on GitHub, browsable in Obsidian, diffable in PRs and merged
by git -- and it is still a Cypher graph that agents query through Relate.

Rules we follow so the vault stays git-friendly:
  * connections are short-lived (Relate allows one writer; edits by people or
    `git merge` are read on the next open)
  * vectors are never written to the vault (they live in an in-memory index)
  * check results are computed live, never written back, so every vault diff
    is a meaningful change a reviewer should look at
  * Relate's engine state (.relate/) and its generated index.md/log.md notes are
    gitignored and rebuilt from the notes, so a merge only ever touches real notes
    and reading a fresh clone never dirties git
"""
from __future__ import annotations

import os
import time
import re
from contextlib import contextmanager
from pathlib import Path

import relate

VAULT_DIR = ".because"

_GITIGNORE = """# Relate engine state is rebuilt from the notes on first open: only notes are committed.
.relate/
.relate.lock
.relate.writer
# Generated navigation notes, rewritten by Relate at every checkpoint.
index.md
log.md
"""

# One bare [[link]] per relationship type lets Relate infer the schema from the notes
# alone, so a fresh clone (or a merge) never depends on engine state.
REL_TYPES = ["ANCHORED_TO", "REJECTED", "SUPERSEDES", "DEPENDS_ON", "CONFLICTS_WITH", "ABOUT"]



class VaultNotFound(RuntimeError):
    pass


def find_root(start: Path | str | None = None) -> Path:
    """Walk up from `start` to the folder holding .because/ (or .git/)."""
    env = os.environ.get("BECAUSE_ROOT")
    if env:
        return Path(env).resolve()
    here = Path(start or os.getcwd()).resolve()
    for p in [here, *here.parents]:
        if (p / VAULT_DIR).is_dir():
            return p
    for p in [here, *here.parents]:
        if (p / ".git").exists():
            return p
    return here


def vault_path(root: Path) -> Path:
    return Path(root) / VAULT_DIR


@contextmanager
def _markdown_codec():
    """Relate reads the codec for *new* stores from the environment. Scope it tightly so
    other stores in this process (e.g. the in-memory search index) keep the default."""
    old = os.environ.get("RELATE_SNAPSHOT_FORMAT")
    os.environ["RELATE_SNAPSHOT_FORMAT"] = "markdown"
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("RELATE_SNAPSHOT_FORMAT", None)
        else:
            os.environ["RELATE_SNAPSHOT_FORMAT"] = old


def _bootstrap(vp: Path) -> None:
    """Fresh clone: notes exist but engine state doesn't. One writable open rebuilds it."""
    if (vp / ".relate" / "manifest.json").exists():
        return
    with _markdown_codec():
        relate.connect(str(vp)).close()


class VaultBusy(RuntimeError):
    pass


@contextmanager
def _writer_lock(vp: Path, timeout: float):
    """One writer at a time across processes (CLI, MCP server, hooks, CI). The lock file lives
    in the gitignored engine folder. Readers never take it."""
    lock_dir = vp / ".relate"
    lock_dir.mkdir(exist_ok=True)
    f = open(lock_dir / "because.lock", "a+")
    deadline, delay = time.monotonic() + timeout, 0.02
    try:
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise VaultBusy(f"another because process is writing to {vp}; try again in a moment") from None
                time.sleep(delay)
                delay = min(delay * 2, 0.5)
        yield
    finally:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        f.close()


@contextmanager
def open_vault(root: Path, read_only: bool = False):
    vp = vault_path(root)
    if not vp.is_dir():
        raise VaultNotFound(f"No decision vault at {vp}. Run `because init` in your repo first.")
    if read_only:
        if not (vp / ".relate" / "manifest.json").exists():
            with _writer_lock(vp, float(os.environ.get("BECAUSE_LOCK_TIMEOUT", 15))):
                _bootstrap(vp)
        conn = relate.connect(str(vp), read_only=True)
        try:
            yield conn
        finally:
            conn.close()
        return
    with _writer_lock(vp, float(os.environ.get("BECAUSE_LOCK_TIMEOUT", 15))):
        _bootstrap(vp)
        conn = relate.connect(str(vp))
        try:
            yield conn
        finally:
            conn.close()


def init(root: Path) -> Path:
    vp = vault_path(root)
    vp.mkdir(parents=True, exist_ok=True)
    # The codec is recorded in the manifest on first open; later opens need nothing.
    with _markdown_codec():
        conn = relate.connect(str(vp))
    conn.execute("""MERGE (m:Meta {name: 'schema'})
                    SET m.note = 'Declares the relationship types so this vault can be rebuilt from its notes alone. Keep this file.'""")
    for t in REL_TYPES:
        conn.execute(f"MATCH (m:Meta {{name: 'schema'}}) MERGE (m)-[:{t}]->(m)")
    conn.close()
    (vp / ".gitignore").write_text(_GITIGNORE)
    return vp


def rows(conn, cypher: str, params: dict | None = None) -> list[dict]:
    return [dict(r) for r in conn.execute(cypher, params or {}).fetchall()]


_UNSAFE = re.compile(r"[\\:*?\"<>|#^\[\]]")


def note_name(*parts: str, limit: int = 90) -> str:
    """A note filename that is unique, readable and safe on every OS."""
    text = " ".join(p for p in parts if p)
    text = _UNSAFE.sub("", text).replace("/", "-")
    text = re.sub(r"\s+", " ", text).strip(" .")
    return text[:limit].rstrip(" .") or "untitled"
