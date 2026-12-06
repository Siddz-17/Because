"""Anchors tie a decision to the code it governs, and notice when that code moves.

An anchor is a path (file or directory) plus an optional symbol, e.g.
`src/payments/retry.py#charge_with_retry` or `src/payments` (a whole package).

For Python symbols the fingerprint is a hash of the AST, so reformatting or
editing comments does not count as drift -- only a real change to the code does.
Other files are fingerprinted on their whitespace-normalised text.
"""
from __future__ import annotations

import ast
import hashlib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Anchor:
    path: str          # repo-relative, forward slashes, no trailing slash
    symbol: str = ""   # "func", "Class", "Class.method" (Python) or "" for whole file

    @classmethod
    def parse(cls, spec: str) -> "Anchor":
        path, _, symbol = spec.partition("#")
        return cls(path.strip().strip("/").replace("\\", "/"), symbol.strip())

    def __str__(self) -> str:
        return f"{self.path}#{self.symbol}" if self.symbol else self.path


def _h(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _normalise(text: str) -> str:
    return "\n".join(l.rstrip() for l in text.splitlines() if l.strip())


def _find_symbol(tree: ast.AST, dotted: str):
    scope = tree
    for part in dotted.split("."):
        found = None
        for node in ast.iter_child_nodes(scope):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) \
                    and node.name == part:
                found = node
                break
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if any(isinstance(t, ast.Name) and t.id == part for t in targets):
                    found = node
                    break
        if found is None:
            return None
        scope = found
    return scope


def fingerprint(root: Path, anchor: Anchor) -> tuple[str, str]:
    """Return (kind, hash). kind is file | dir | symbol | missing."""
    target = Path(root) / anchor.path
    if not target.exists():
        return "missing", ""
    if target.is_dir():
        return "dir", ""          # directories scope decisions; they don't drift
    text = target.read_text(encoding="utf-8", errors="replace")
    if not anchor.symbol:
        if target.suffix == ".py":
            try:  # comments and formatting are not drift
                return "file", _h(ast.dump(ast.parse(text), include_attributes=False))
            except SyntaxError:
                pass
        return "file", _h(_normalise(text))
    if target.suffix == ".py":
        try:
            node = _find_symbol(ast.parse(text), anchor.symbol)
        except SyntaxError:
            node = None
        if node is None:
            return "missing", ""
        return "symbol", _h(ast.dump(node, include_attributes=False))
    # Non-Python symbol: hash the file but require the name to still appear.
    if anchor.symbol not in text:
        return "missing", ""
    return "symbol", _h(_normalise(text))
