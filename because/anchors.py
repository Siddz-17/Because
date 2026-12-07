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

from . import lang, paths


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


_SKIP_FIELDS = {"ctx", "type_comment", "kind"}


def _stable_dump(node) -> str:
    """An AST serialisation that is the same on every Python version: empty fields (such as
    `type_params`, added in 3.12) are left out, so a vault recorded on one version verifies
    on another."""
    if isinstance(node, ast.AST):
        parts = []
        for name, value in ast.iter_fields(node):
            if name in _SKIP_FIELDS or value is None or value == []:
                continue
            parts.append(f"{name}={_stable_dump(value)}")
        return f"{type(node).__name__}({','.join(parts)})"
    if isinstance(node, list):
        return "[" + ",".join(_stable_dump(v) for v in node) + "]"
    return f"{type(node).__name__}:{node!r}"


def _py_hash(node: ast.AST) -> str:
    import copy
    return _h(_stable_dump(_strip_docstrings(copy.deepcopy(node))))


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


_DEF = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _defined_here(scope: ast.AST, name: str) -> list:
    """Definitions of `name` directly in `scope`, including ones inside if/try/with blocks
    (conditional definitions, version guards), in source order."""
    out, stack = [], list(reversed(list(ast.iter_child_nodes(scope))))
    while stack:
        node = stack.pop()
        if isinstance(node, _DEF):
            if node.name == name:
                out.append(node)
            continue  # a nested def is its own scope
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id == name for t in targets):
                out.append(node)
            continue
        if isinstance(node, (ast.If, ast.Try, ast.With, ast.AsyncWith)) or type(node).__name__ == "TryStar":
            stack.extend(reversed(list(ast.iter_child_nodes(node))))
    return out


def _find_symbols(tree: ast.AST, dotted: str, module: str = "") -> list:
    """Every definition `dotted` can mean. `Class.method`, nested classes, duplicate or
    overloaded definitions (all returned), and an optional module prefix (`retry.charge`)."""
    parts = [p.split("(")[0] for p in dotted.split(".")]
    if module and len(parts) > 1 and parts[0] == module and not _defined_here(tree, parts[0]):
        parts = parts[1:]
    frontier = [tree]
    for part in parts:
        frontier = [m for scope in frontier for m in _defined_here(scope, part)]
        if not frontier:
            return []
    return frontier


def _find_symbol(tree: ast.AST, dotted: str):
    found = _find_symbols(tree, dotted)
    return found[0] if found else None


def legacy_fingerprint(root: Path, anchor: Anchor) -> str:
    """The pre-0.2 text fingerprint for non-Python files, so older vaults still verify."""
    try:
        target = paths.resolve(root, anchor.path)
    except paths.UnsafePath:
        return ""
    if not target.is_file():
        return ""
    text = paths.read_text(target)
    if text is None:
        return ""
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


def legacy_fingerprints(root: Path, anchor: Anchor) -> set[str]:
    """Every older fingerprint scheme's hash for this anchor (0.1 text and AST dumps, 0.2
    docstring-stripped AST dumps), so vaults recorded by earlier versions still verify."""
    out = {legacy_fingerprint(root, anchor)}
    try:
        target = paths.resolve(root, anchor.path)
    except paths.UnsafePath:
        return set()
    if target.suffix == ".py" and target.is_file():
        text = paths.read_text(target)
        try:
            tree = ast.parse(text or "")
        except (SyntaxError, ValueError):
            return out - {""}
        node = _find_symbol(tree, anchor.symbol) if anchor.symbol else tree
        if node is not None:
            out.add(_h(ast.dump(_strip_docstrings(node), include_attributes=False)))
    return out - {""}


_CACHE: dict = {}


def fingerprint(root: Path, anchor: Anchor) -> tuple[str, str]:
    """Return (kind, hash). kind is file | dir | symbol | missing | unparseable | unsafe.

    Results are cached per (file, size, modification time, symbol), so a long-running MCP
    server or a big vault only re-parses files that changed."""
    try:
        target = paths.resolve(root, anchor.path)
    except paths.UnsafePath:
        return "unsafe", ""
    if not target.exists():
        return "missing", ""
    if target.is_dir():
        return "dir", ""          # directories scope decisions; they don't drift
    st = target.stat()
    key = (str(target.resolve()), st.st_size, st.st_mtime_ns, anchor.symbol)
    hit = _CACHE.get(key)
    if hit is None:
        hit = _fingerprint(target, anchor)
        if len(_CACHE) > 20000:
            _CACHE.clear()
        _CACHE[key] = hit
    return hit


def _fingerprint(target: Path, anchor: Anchor) -> tuple[str, str]:
    text = paths.read_text(target)
    if text is None:  # too large to parse: any byte change is drift
        return ("symbol" if anchor.symbol else "file"), hashlib.sha256(target.read_bytes()).hexdigest()[:16]
    if target.suffix == ".py":
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            return "unparseable", ""
        if not anchor.symbol:
            return "file", _py_hash(tree)
        nodes = _find_symbols(tree, anchor.symbol, target.stem)
        if not nodes:
            return "missing", ""
        return "symbol", _py_hash(nodes[0]) if len(nodes) == 1 else _h("|".join(_py_hash(n) for n in nodes))
    structural = lang.fingerprint(text, target.suffix, anchor.symbol)
    if structural is not None:
        return structural
    if not anchor.symbol:
        return "file", _h(_normalise_code_text(text, target))
    # Language without a parser here: hash the file but require the name to still appear.
    if anchor.symbol.split("(")[0].split(".")[-1] not in text:
        return "missing", ""
    return "symbol", _h(_normalise_code_text(text, target))


def symbol_lines(root: Path, anchor: Anchor) -> tuple[int, int] | None:
    """Current (first, last) line of the anchored symbol, for scoping drift evidence."""
    if not anchor.symbol:
        return None
    try:
        target = paths.resolve(root, anchor.path)
    except paths.UnsafePath:
        return None
    text = paths.read_text(target) if target.is_file() else None
    if text is None:
        return None
    if target.suffix == ".py":
        try:
            nodes = _find_symbols(ast.parse(text), anchor.symbol, target.stem)
        except (SyntaxError, ValueError):
            return None
        return (min(n.lineno for n in nodes), max(n.end_lineno or n.lineno for n in nodes)) if nodes else None
    root_node = lang.parse(text, target.suffix)
    if root_node is None:
        return None
    nodes = lang.find_symbols(root_node, anchor.symbol)
    return (min(n.start_point[0] for n in nodes) + 1, max(n.end_point[0] for n in nodes) + 1) if nodes else None
