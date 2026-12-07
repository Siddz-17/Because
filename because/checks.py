"""Executable checks: the part of a decision a machine can verify.

A check is one line of a small language, stored in the decision's frontmatter.

Text rules (any file type; regex per line):
    absent: print\\(  in src/**/*.py          nobody uses print() in src
    present: structlog  in src/**/*.py        structlog is actually used
    exists: src/payments/idempotency.py       the file the decision relies on
    missing: src/legacy_retry.py              the thing we removed stays removed

Code rules (read the syntax tree, so comments and strings never match):
    never-calls: fetch in src/components/**/*.tsx      no component calls fetch()
    calls: backoff_delay in src/payments/retry.py      the retry loop still uses jitter
    arg: client.charge(idempotency_key != None) in src/**/*.py
                                                       every charge passes a real key (Python)
    value: KEY_TTL_SECONDS == 86400 in src/payments/idempotency.py
                                                       a constant keeps its value (arithmetic is evaluated)

Config rules (YAML, JSON or TOML; `*` matches every list item or map value):
    config: on.push.branches == [main] in .github/workflows/deploy.yml
    config: spec.template.spec.containers.*.resources.limits exists in k8s/*.yaml

Operators: == != < <= > >= contains, and `exists` / `absent` for config keys.
Paths and globs are relative to the repo root and may not leave it (see paths.py).
Regexes run with a time limit, and files above BECAUSE_MAX_FILE_BYTES are skipped, with a note.
"""
from __future__ import annotations

import ast
import json
import operator
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import paths

try:  # the `regex` module supports a timeout, which guards against catastrophic backtracking
    import regex as _rx
except ImportError:  # pragma: no cover
    _rx = None

REGEX_TIMEOUT = 0.25  # seconds per file
_SKIP = {".git", ".because", "node_modules", ".venv", "venv", "__pycache__", "dist", "build"}

_TEXT = re.compile(r"^\s*(absent|present)\s*:\s*(.+?)\s+in\s+(\S+)\s*$")
_PATH = re.compile(r"^\s*(exists|missing)\s*:\s*(\S+)\s*$")
_CALL = re.compile(r"^\s*(calls|never-calls)\s*:\s*([\w.$:]+)\s+in\s+(\S+)\s*$")
_ARG = re.compile(r"^\s*arg\s*:\s*([\w.]+)\(\s*(\w+)\s*(?:(==|!=|<=|>=|<|>|contains)\s*(.+?))?\s*\)\s+in\s+(\S+)\s*$")
_VALUE = re.compile(r"^\s*value\s*:\s*([\w.]+)\s*(==|!=|<=|>=|<|>|contains)\s*(.+?)\s+in\s+(\S+)\s*$")
_CONFIG = re.compile(r"^\s*config\s*:\s*(\S+)\s+(?:(exists|absent)|(==|!=|<=|>=|<|>|contains)\s+(.+?))\s+in\s+(\S+)\s*$")

_OPS = {"==": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le, ">": operator.gt,
        ">=": operator.ge, "contains": lambda a, b: b in a if a is not None else False}


@dataclass
class CheckResult:
    check: str
    ok: bool
    evidence: list[str] = field(default_factory=list)


class _Bad(ValueError):
    pass


# ------------------------------------------------------------------------------- parsing

def _parse(check: str) -> tuple:
    """(kind, fields...) for a valid check; raises _Bad with a readable message otherwise."""
    for rx, kind in ((_PATH, "path"), (_CALL, "call"), (_ARG, "arg"), (_VALUE, "value"),  # noqa: B007
                     (_CONFIG, "config"), (_TEXT, "text")):
        m = rx.match(check)
        if m:
            break
    else:
        raise _Bad(f"can't parse check {check!r}. Use absent/present/exists/missing, calls/never-calls, "
                   "arg, value or config (see `because record --help`).")
    g = m.groups()
    where = g[{"path": 1, "call": 2, "arg": 4, "value": 3, "config": 4, "text": 2}[kind]]
    why = paths.problem(where, glob=True)
    if why:
        raise _Bad(f"unsafe path in {check!r}: {why}")
    if kind == "text":
        try:
            (_rx or re).compile(g[1])
        except Exception as e:  # noqa: BLE001  (re.error or regex.error)
            raise _Bad(f"bad regex in {check!r}: {e}") from None
        if len(g[1]) > 500:
            raise _Bad(f"regex in {check!r} is longer than 500 characters")
    literal_at = {"arg": 3, "value": 2, "config": 3}.get(kind)
    if literal_at is not None and g[literal_at] is not None:
        _literal(g[literal_at])
    return (kind, *g)


def validate(check: str) -> str | None:
    """Return an error message if `check` is not valid (syntax, regex or unsafe path), else None."""
    try:
        _parse(check)
    except _Bad as e:
        return str(e)
    return None


def _literal(text: str):
    """A YAML-style literal: 86400, 24 * 3600, "x", [main], true, None, {a: 1}."""
    t = text.strip()
    if t in ("None", "null", "~"):
        return None
    try:
        return _const_eval(ast.parse(t, mode="eval").body, {})
    except (SyntaxError, _Bad, ValueError):
        pass
    try:
        import yaml
        return yaml.safe_load(t)
    except Exception as e:  # noqa: BLE001
        raise _Bad(f"can't read literal {text!r}: {e}") from None


_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}


def _const_eval(node, names: dict):
    """Evaluate constants and arithmetic only; never calls anything."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in names:
            return names[node.id]
        if node.id in ("true", "True"):
            return True
        if node.id in ("false", "False"):
            return False
        raise _Bad(f"unknown name {node.id}")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _const_eval(node.operand, names)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        left, right = _const_eval(node.left, names), _const_eval(node.right, names)
        if isinstance(node.op, ast.Pow) and abs(right) > 64:
            raise _Bad("exponent too large")
        return _BIN[type(node.op)](left, right)
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_const_eval(e, names) for e in node.elts]
    if isinstance(node, ast.Dict):
        return {_const_eval(k, names): _const_eval(v, names) for k, v in zip(node.keys, node.values)}
    raise _Bad(f"not a constant: {ast.dump(node)[:60]}")


# ------------------------------------------------------------------------------- files

def _files(root: Path, glob: str):
    """Files matching `glob`, never outside the repo (symlinks are resolved and checked)."""
    root = Path(root)
    for p in sorted(root.glob(glob)):
        try:
            rel_parts = p.relative_to(root).parts
        except ValueError:
            continue
        if set(rel_parts) & _SKIP or not p.is_file() or not paths.inside(root, p):
            continue
        yield p


def _rel(root: Path, p: Path) -> str:
    return p.relative_to(root).as_posix()


def _search(rx, line: str, budget: list) -> bool:
    if _rx is None:
        return bool(rx.search(line))
    import time
    start = time.perf_counter()
    try:
        return bool(rx.search(line, timeout=max(budget[0], 0.001)))
    finally:
        budget[0] -= time.perf_counter() - start


# ------------------------------------------------------------------------------- runners

def run(root: Path, check: str, max_evidence: int = 3) -> CheckResult:
    root = Path(root)
    try:
        kind, *g = _parse(check)
    except _Bad as e:
        return CheckResult(check, False, [str(e)])
    try:
        return {"path": _run_path, "text": _run_text, "call": _run_call, "arg": _run_arg,
                "value": _run_value, "config": _run_config}[kind](root, check, g, max_evidence)
    except TimeoutError:
        return CheckResult(check, False, ["regex took too long (possible catastrophic backtracking); simplify it"])


def _run_path(root, check, g, _max):
    kind, path = g
    try:
        exists = paths.resolve(root, path).exists()
    except paths.UnsafePath as e:
        return CheckResult(check, False, [str(e)])
    ok = exists if kind == "exists" else not exists
    return CheckResult(check, ok, [] if ok else [f"{path} {'is missing' if kind == 'exists' else 'exists'}"])


def _run_text(root, check, g, max_evidence):
    kind, pattern, glob = g
    rx = (_rx or re).compile(pattern)
    hits, skipped = [], []
    for f in _files(root, glob):
        text = paths.read_text(f)
        if text is None:
            skipped.append(_rel(root, f))
            continue
        budget = [REGEX_TIMEOUT]
        for n, line in enumerate(text.splitlines(), 1):
            if _search(rx, line, budget):
                hits.append(f"{_rel(root, f)}:{n}: {line.strip()[:100]}")
                if kind == "present" or len(hits) >= max_evidence:
                    break
        if (hits and kind == "present") or len(hits) >= max_evidence:
            break
    note = [f"skipped {len(skipped)} file(s) over the size limit: {', '.join(skipped[:3])}"] if skipped else []
    if kind == "absent":
        return CheckResult(check, not hits, hits + (note if hits else []))
    return CheckResult(check, bool(hits), [] if hits else [f"no match for /{pattern}/ in {glob}"] + note)


def _py_calls(text: str):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            try:
                name = ast.unparse(node.func)
            except Exception:  # noqa: BLE001
                continue
            out.append((name, node.lineno, node))
    return sorted(out, key=lambda c: c[1])


def _matches(callee: str, want: str) -> bool:
    callee = callee.replace("::", ".").replace("?.", ".")
    want = want.replace("::", ".")
    return callee == want or callee.endswith("." + want) or callee.rstrip("!") == want


_PARSED: dict = {}


def _calls_in(root: Path, f: Path):
    """Calls in a file, cached by (path, size, mtime): many rules over one file parse it once."""
    try:
        st = f.stat()
    except OSError:
        return None, "unreadable"
    key = (str(f), st.st_size, st.st_mtime_ns)
    if key not in _PARSED:
        if len(_PARSED) > 5000:
            _PARSED.clear()
        _PARSED[key] = _calls_in_uncached(root, f)
    return _PARSED[key]


def _calls_in_uncached(root: Path, f: Path):
    from . import lang
    text = paths.read_text(f)
    if text is None:
        return None, "too large"
    if f.suffix == ".py":
        found = _py_calls(text)
        return (None, "does not parse") if found is None else ([(c, n, "") for c, n, _ in found], "")
    found = lang.calls(text, f.suffix)
    if found is None:
        return None, "no parser for this file type"
    return found, ""


def _run_call(root, check, g, max_evidence):
    kind, name, glob = g
    hits, unreadable = [], []
    for f in _files(root, glob):
        found, why = _calls_in(root, f)
        if found is None:
            unreadable.append(f"{_rel(root, f)} ({why})")
            continue
        for callee, line, _ in found:
            if _matches(callee, name):
                hits.append(f"{_rel(root, f)}:{line}: calls {callee}")
                if kind == "calls" or len(hits) >= max_evidence:
                    break
        if (hits and kind == "calls") or len(hits) >= max_evidence:
            break
    note = [f"could not read {len(unreadable)} file(s): {', '.join(unreadable[:3])}"] if unreadable else []
    if kind == "never-calls":
        return CheckResult(check, not hits, hits + (note if hits else []))
    return CheckResult(check, bool(hits), [] if hits else [f"nothing in {glob} calls {name}"] + note)


def _run_arg(root, check, g, max_evidence):
    name, kw, op, literal, glob = g
    want = _literal(literal) if op else None
    bad, seen = [], 0
    for f in _files(root, glob):
        if f.suffix != ".py":
            continue
        text = paths.read_text(f)
        found = _py_calls(text) if text is not None else None
        if found is None:
            continue
        for callee, line, node in found:
            if not _matches(callee, name):
                continue
            seen += 1
            arg = next((k.value for k in node.keywords if k.arg == kw), None)
            if arg is None:
                bad.append(f"{_rel(root, f)}:{line}: {callee}(...) does not pass {kw}")
            elif op:
                try:
                    actual = _const_eval(arg, {})
                except _Bad:
                    continue  # a variable: can't judge statically, so not a violation
                if not _OPS[op](actual, want):
                    bad.append(f"{_rel(root, f)}:{line}: {callee}({kw}={actual!r}), expected {kw} {op} {want!r}")
            if len(bad) >= max_evidence:
                break
    if not seen:
        return CheckResult(check, False, [f"no call to {name} found in {glob}"])
    return CheckResult(check, not bad, bad)


def _module_constants(tree: ast.Module) -> dict:
    names: dict = {}
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        value = getattr(node, "value", None)
        for t in targets:
            if isinstance(t, ast.Name) and value is not None:
                try:
                    names[t.id] = _const_eval(value, names)
                except _Bad:
                    pass
    return names


_ASSIGN_OTHER = r"(?:const|let|var|final|static|val|pub\s+const|const\s+\w+)?\s*(?:[\w<>\[\]]+\s+)?{name}\s*(?::[^=]+)?=\s*([^;\n]+)"


def _value_of(text: str, suffix: str, name: str):
    if suffix == ".py":
        tree = ast.parse(text)
        scope_names = _module_constants(tree)
        if "." in name:  # Class.ATTR
            cls, attr = name.rsplit(".", 1)
            for node in tree.body:
                if isinstance(node, ast.ClassDef) and node.name == cls:
                    return _module_constants(ast.Module(body=node.body, type_ignores=[])).get(attr, _MISSING)
            return _MISSING
        return scope_names.get(name, _MISSING)
    m = re.search(_ASSIGN_OTHER.format(name=re.escape(name.split(".")[-1])), text)
    if not m:
        return _MISSING
    raw = m.group(1).strip().rstrip(",")
    try:
        return _const_eval(ast.parse(raw, mode="eval").body, {})
    except (SyntaxError, _Bad):
        return _MISSING


_MISSING = object()


def _run_value(root, check, g, _max):
    name, op, literal, glob = g
    want = _literal(literal)
    files = list(_files(root, glob))
    if not files:
        return CheckResult(check, False, [f"{glob} not found"])
    for f in files:
        text = paths.read_text(f)
        if text is None:
            continue
        try:
            actual = _value_of(text, f.suffix, name)
        except SyntaxError:
            return CheckResult(check, False, [f"{_rel(root, f)} does not parse"])
        if actual is _MISSING:
            continue
        ok = _OPS[op](actual, want)
        return CheckResult(check, ok, [] if ok else [f"{_rel(root, f)}: {name} is {actual!r}, expected {op} {want!r}"])
    return CheckResult(check, False, [f"{name} is not assigned a constant in {glob}"])


def _load_config(f: Path):
    text = paths.read_text(f)
    if text is None:
        raise _Bad("too large")
    if f.suffix == ".json":
        return [json.loads(text)]
    if f.suffix == ".toml":
        from ._compat import tomllib
        return [tomllib.loads(text)]
    import yaml
    return [d for d in yaml.safe_load_all(text) if d is not None]


def _walk(node, keys: list[str]):
    """Every value at the dotted key path; `*` fans out over lists and maps."""
    if not keys:
        yield node
        return
    k, rest = keys[0], keys[1:]
    if k == "*":
        items = node if isinstance(node, list) else list(node.values()) if isinstance(node, dict) else []
        for item in items:
            yield from _walk(item, rest)
    elif isinstance(node, dict):
        # PyYAML reads the bare key `on` (GitHub Actions) as True
        for cand in (k, True if k == "on" else None, int(k) if k.isdigit() else None):
            if cand is not None and cand in node:
                yield from _walk(node[cand], rest)
                return
    elif isinstance(node, list) and k.isdigit() and int(k) < len(node):
        yield from _walk(node[int(k)], rest)


def _run_config(root, check, g, max_evidence):
    key, existence, op, literal, glob = g
    want = _literal(literal) if op else None
    files = list(_files(root, glob))
    if not files:
        return CheckResult(check, False, [f"{glob} not found"])
    bad, found_any = [], False
    for f in files:
        try:
            docs = _load_config(f)
        except Exception as e:  # noqa: BLE001
            bad.append(f"{_rel(root, f)}: can't read ({e})")
            continue
        values = [v for d in docs for v in _walk(d, key.split("."))]
        found_any = found_any or bool(values)
        if existence == "absent":
            if values:
                bad.append(f"{_rel(root, f)}: {key} is set ({values[0]!r})")
        elif existence == "exists":
            if not values:
                bad.append(f"{_rel(root, f)}: {key} is not set")
        else:
            for v in values:
                try:
                    ok = _OPS[op](v, want)
                except TypeError:
                    ok = False
                if not ok:
                    bad.append(f"{_rel(root, f)}: {key} is {v!r}, expected {op} {want!r}")
    if op and not found_any:
        bad.append(f"{key} not found in {glob}")
    return CheckResult(check, not bad, bad[:max_evidence])
