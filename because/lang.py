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


def _split_signature(part: str) -> tuple[str, str | None]:
    """`charge(int, String)` -> ("charge", "int,String"); `charge` -> ("charge", None)."""
    if part.endswith(")") and "(" in part:
        name, _, sig = part[:-1].partition("(")
        return name.strip(), "".join(sig.split())
    return part, None


def _params(node) -> str:
    p = node.child_by_field_name("parameters")
    if p is None:
        return ""
    types = []
    for c in p.named_children:
        t = c.child_by_field_name("type")
        types.append("".join((t.text if t is not None else c.text).decode().split()))
    return ",".join(types)


def find_symbols(root, dotted: str) -> list:
    """Every definition `a.b.c` can mean: definitions named a, containing b, containing c.
    All candidates are kept at each level (a struct and its impl block can share a name;
    overloads share a name). `name(T1,T2)` picks overloads by parameter types."""
    parts = dotted.split(".")
    frontier = [root]
    for i, part in enumerate(parts):
        name, sig = _split_signature(part)
        nxt = [m for scope in frontier for m in _find_all(scope, name)]
        if sig is not None and i == len(parts) - 1:
            nxt = [m for m in nxt if _params(m).replace(" ", "") == sig or
                   [x.split()[-1] if x else x for x in _params(m).split(",")] == sig.split(",")]
        frontier = nxt
        if not frontier:
            break
    if not frontier and len(parts) >= 2:  # Go: methods live outside their type, tied by the receiver
        m = _go_method(root, parts[-2], _split_signature(parts[-1])[0])
        frontier = [m] if m is not None else []
    # a match nested inside another match is part of it: keep the outermost
    spans = [(m.start_byte, m.end_byte) for m in frontier]
    return [m for m in frontier if not any(s <= m.start_byte and m.end_byte <= e and (s, e) != (m.start_byte, m.end_byte)
                                           for s, e in spans)]


def find_symbol(root, dotted: str):
    found = find_symbols(root, dotted)
    return found[0] if found else None


def parse(text: str, suffix: str):
    """The syntax tree's root node, or None when this language isn't supported here."""
    lang = language_for(suffix)
    parser = _parser(lang) if lang else None
    return None if parser is None else parser.parse(text.encode("utf-8")).root_node


def fingerprint(text: str, suffix: str, symbol: str = "") -> tuple[str, str] | None:
    """(kind, hash) from the syntax tree, or None when this language isn't supported here.
    kind is file | symbol | missing | unparseable. Overloads and duplicate definitions are
    hashed together, so a change to any of them is drift."""
    root = parse(text, suffix)
    if root is None:
        return None
    if root.has_error:
        return "unparseable", ""
    if not symbol:
        return "file", _digest(root)
    nodes = find_symbols(root, symbol)
    if not nodes:
        return "missing", ""
    return "symbol", _digest(nodes[0]) if len(nodes) == 1 else hashlib.sha256(
        "|".join(_digest(n) for n in nodes).encode()).hexdigest()[:16]


_CALLS = {"call_expression": "function", "method_invocation": "name", "macro_invocation": "macro",
          "new_expression": "constructor"}


def calls(text: str, suffix: str) -> list[tuple[str, int, str]] | None:
    """Every call in the file as (callee text, line, call text), or None if unsupported.
    Comments and strings are never mistaken for calls."""
    root = parse(text, suffix)
    if root is None:
        return None
    out, stack = [], [root]
    while stack:
        n = stack.pop()
        field = _CALLS.get(n.type)
        if field:
            f = n.child_by_field_name(field)
            if f is not None:
                callee = f.text.decode()
                if n.type == "method_invocation":
                    obj = n.child_by_field_name("object")
                    callee = (obj.text.decode() + "." if obj is not None else "") + callee
                out.append(("".join(callee.split()), n.start_point[0] + 1, n.text.decode()[:120]))
        stack.extend(n.children)
    return sorted(out, key=lambda c: c[1])
