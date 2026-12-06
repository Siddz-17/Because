"""Structural fingerprints for non-Python code, via tree-sitter.

For JavaScript, TypeScript (and TSX), Go, Rust and Java, a file or a named symbol is
fingerprinted from its syntax tree with comments dropped and whitespace ignored, so
reformatting or editing comments is not drift, while any real code change is.

Symbols are found by name: `formatDate`, `OrderList`, `Pay.charge` (class/impl member),
`S.Do` (Go method with receiver S). Python keeps using the standard ast module (anchors.py).
Without tree-sitter installed, callers fall back to whitespace-normalised text.
"""
from __future__ import annotations

import hashlib

try:
    import tree_sitter as _ts
except ImportError:  # optional at runtime: text fingerprints still work
    _ts = None

_SUFFIX = {".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "javascript",
           ".ts": "typescript", ".mts": "typescript", ".cts": "typescript", ".tsx": "tsx",
           ".go": "go", ".rs": "rust", ".java": "java"}
_PARSERS: dict = {}


def language_for(suffix: str) -> str | None:
    return _SUFFIX.get(suffix.lower())


def _parser(lang: str):
    if _ts is None:
        return None
    if lang not in _PARSERS:
        try:
            if lang == "javascript":
                import tree_sitter_javascript as m; ptr = m.language()
            elif lang == "typescript":
                import tree_sitter_typescript as m; ptr = m.language_typescript()
            elif lang == "tsx":
                import tree_sitter_typescript as m; ptr = m.language_tsx()
            elif lang == "go":
                import tree_sitter_go as m; ptr = m.language()
            elif lang == "rust":
                import tree_sitter_rust as m; ptr = m.language()
            elif lang == "java":
                import tree_sitter_java as m; ptr = m.language()
            else:
                return None
            _PARSERS[lang] = _ts.Parser(_ts.Language(ptr))
        except ImportError:
            _PARSERS[lang] = None
    return _PARSERS[lang]


def supported(suffix: str) -> bool:
    lang = language_for(suffix)
    return bool(lang and _parser(lang))


def _structure(node, out: list) -> None:
    if "comment" in node.type:
        return
    if node.child_count == 0:
        out.append(f"{node.type}:{node.text.decode('utf-8', 'replace')}")
        return
    out.append(f"({node.type}")
    for c in node.children:
        _structure(c, out)
    out.append(")")


def _digest(node) -> str:
    parts: list = []
    _structure(node, parts)
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:16]


def _name_of(node) -> str | None:
    for field in ("name", "type"):  # Rust `impl S` names its block by the `type` field
        n = node.child_by_field_name(field)
        if n is not None and n.type in ("identifier", "type_identifier", "property_identifier",
                                         "field_identifier", "scoped_type_identifier", "generic_type"):
            text = n.text.decode()
            return text.split("<")[0].split("::")[-1]
    return None


_DEFS = ("function", "method", "class", "interface", "struct", "enum", "trait", "impl", "type_spec",
         "type_alias", "variable_declarator", "lexical_declaration", "const_spec", "var_spec", "mod_item",
         "record", "annotation_type", "constructor", "field_declaration", "public_field_definition")


def _is_def(node) -> bool:
    return any(k in node.type for k in _DEFS)


def _find_all(node, name: str) -> list:
    """Every definition named `name` under `node`, in source order."""
    out, stack = [], [node]
    while stack:
        n = stack.pop()
        if n is not node and _is_def(n) and _name_of(n) == name:
            out.append(n)
        stack.extend(reversed(n.children))
    return out


def _go_method(root, owner: str, name: str):
    stack = [root]
    while stack:
        n = stack.pop()
        if n.type == "method_declaration" and _name_of(n) == name:
            recv = n.child_by_field_name("receiver")
            if recv is not None and owner in recv.text.decode():
                return n
        stack.extend(n.children)
    return None


def find_symbol(root, dotted: str):
    """Resolve `a.b.c`: any definition named a containing one named b containing c.
    Tries every candidate at each level (a struct and its impl block can share a name)."""
    parts = dotted.split(".")
    frontier = [root]
    for part in parts:
        frontier = [m for scope in frontier for m in _find_all(scope, part)]
        if not frontier:
            break
    if frontier:
        return frontier[0]
    if len(parts) >= 2:  # Go: methods live outside their type, tied by the receiver
        return _go_method(root, parts[-2], parts[-1])
    return None


def fingerprint(text: str, suffix: str, symbol: str = "") -> tuple[bool, str] | None:
    """(found, hash) from the syntax tree, or None when this language isn't supported here."""
    lang = language_for(suffix)
    parser = _parser(lang) if lang else None
    if parser is None:
        return None
    root = parser.parse(text.encode("utf-8")).root_node
    if not symbol:
        return True, _digest(root)
    node = find_symbol(root, symbol)
    return (False, "") if node is None else (True, _digest(node))
