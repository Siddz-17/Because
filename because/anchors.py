"""Anchors tie a decision to the code it governs, and notice when that code moves.

An anchor is a path (file or directory) plus an optional symbol, e.g.
`src/payments/retry.py#charge_with_retry` or `src/payments` (a whole package).

Python files and symbols are fingerprinted from the standard-library AST; JavaScript,
TypeScript, Go, Rust and Java from tree-sitter syntax trees (see lang.py). Either way,
reformatting or editing comments does not count as drift -- only a real code change does.
Other files (YAML, Terraform, SQL, Dockerfiles...) use whitespace-normalised text.
"""
from __future__ import annotations

import ast
import hashlib
from dataclasses import dataclass
from pathlib import Path

from . import lang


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


def _strip_docstrings(tree: ast.AST) -> ast.AST:
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
                    and isinstance(body[0].value.value, str):
                node.body = body[1:] or [ast.Pass()]
    return tree


def _py_hash(node: ast.AST) -> str:
    return _h(ast.dump(_strip_docstrings(node), include_attributes=False))


_LINE_COMMENT = {".py": "#", ".tf": "#", ".yml": "#", ".yaml": "#", ".toml": "#", ".sh": "#", ".rb": "#",
                 ".sql": "--", ".hcl": "#", ".ini": ";", ".cfg": "#", ".env": "#"}


def _comment_marker(target: Path) -> str | None:
    if target.name.startswith("Dockerfile") or target.name in ("Makefile", ".gitignore", "requirements.txt"):
        return "#"
    return _LINE_COMMENT.get(target.suffix.lower())


def _normalise_code_text(text: str, target: Path) -> str:
    """Whitespace-normalised text with full-line comments removed (for YAML, Terraform, SQL...)."""
    marker = _comment_marker(target)
    lines = [l.rstrip() for l in text.splitlines() if l.strip()]
    if marker:
        lines = [l for l in lines if not l.lstrip().startswith(marker)]
    return "\n".join(" ".join(l.split()) for l in lines)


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


def legacy_fingerprint(root: Path, anchor: Anchor) -> str:
    """The pre-0.2 text fingerprint for non-Python files, so older vaults still verify."""
    target = Path(root) / anchor.path
    if not target.is_file():
        return ""
    text = target.read_text(encoding="utf-8", errors="replace")
    if target.suffix == ".py":
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return ""
        node = _find_symbol(tree, anchor.symbol) if anchor.symbol else tree
        return _h(ast.dump(node, include_attributes=False)) if node is not None else ""
    if anchor.symbol and anchor.symbol not in text:
        return ""
    return _h(_normalise(text))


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
                return "file", _py_hash(ast.parse(text))
            except SyntaxError:
                pass
        structural = lang.fingerprint(text, target.suffix)
        if structural is not None:
            return "file", structural[1]
        return "file", _h(_normalise_code_text(text, target))
    if target.suffix == ".py":
        try:
            node = _find_symbol(ast.parse(text), anchor.symbol)
        except SyntaxError:
            node = None
        if node is None:
            return "missing", ""
        return "symbol", _py_hash(node)
    structural = lang.fingerprint(text, target.suffix, anchor.symbol)
    if structural is not None:
        found, h = structural
        return ("symbol", h) if found else ("missing", "")
    # Language without a parser here: hash the file but require the name to still appear.
    if anchor.symbol not in text:
        return "missing", ""
    return "symbol", _h(_normalise_code_text(text, target))
