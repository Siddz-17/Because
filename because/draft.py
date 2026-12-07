"""Draft decision records from what people already write: pull request descriptions and diffs.

Drafts are proposals. `because draft --record` stores them with approval pending, so a person
decides which become decisions (`because approve <id>`). Nothing here calls a model or a network.

From a PR description, these sections are recognised (any heading level, or `Label:` lines):
    Decision / What        -> title and choice
    Why / Rationale / Because / Context -> rationale
    Rejected / Alternatives (considered) -> rejected options, one per bullet, "option: reason"
    Constraint / Rule      -> becomes a hard constraint

From a diff (base..HEAD plus the working tree), dependency changes in package.json,
requirements*.txt, pyproject.toml, go.mod and Cargo.toml become "Adopt X" / "Remove X"
drafts with a present/absent rule, and changed base images in Dockerfiles are noted.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import gitops, paths

_HEAD = re.compile(r"^\s{0,3}(?:#{1,6}\s*|\*\*)?([A-Za-z][A-Za-z ]{1,40}?)(?:\*\*)?\s*:?\s*$")
_LABEL = re.compile(r"^\s*(?:[-*]\s*)?\*{0,2}([A-Za-z][A-Za-z ]{1,30}?)\*{0,2}\s*:\s*(.+)$")
_SECTIONS = {
    "decision": "decision", "what": "decision", "summary": "decision", "change": "decision",
    "why": "why", "rationale": "why", "because": "why", "context": "why", "motivation": "why", "reason": "why",
    "rejected": "rejected", "alternatives": "rejected", "alternatives considered": "rejected",
    "options considered": "rejected", "considered": "rejected",
    "constraint": "constraint", "rule": "constraint",
}


def _section(name: str) -> str | None:
    return _SECTIONS.get(name.strip().lower())


def from_text(text: str, source: str = "") -> list[dict]:
    """One draft from a PR description (or none, if there is no decision and no why)."""
    parts: dict[str, list[str]] = {"decision": [], "why": [], "rejected": [], "constraint": []}
    current = None
    for line in text.splitlines():
        m = _LABEL.match(line)
        if m and _section(m.group(1)):
            current = _section(m.group(1))
            parts[current].append(m.group(2).strip())
            continue
        h = _HEAD.match(line)
        if h and _section(h.group(1)):
            current = _section(h.group(1))
            continue
        if line.lstrip().startswith("#"):
            current = None
            continue
        if current and line.strip():
            parts[current].append(line.strip())
    decision = " ".join(_unbullet(x) for x in parts["decision"]).strip() or " ".join(_unbullet(x) for x in parts["constraint"]).strip()
    why = " ".join(_unbullet(x) for x in parts["why"]).strip()
    if not decision or not why:
        return []
    rejected = []
    for item in parts["rejected"]:
        item = _unbullet(item)
        m = re.match(r"(.+?)\s*(?::|—|–| - |\bbecause\b)\s*(.+)", item)
        if m:
            rejected.append({"text": m.group(1).strip(" *"), "reason": m.group(2).strip()})
        elif item:
            rejected.append({"text": item.strip(" *"), "reason": "(reason not given in the description)"})
    title = re.split(r"(?<=[.!?])\s", decision)[0][:120]
    return [{"title": title, "choice": decision, "rationale": why, "rejected": rejected,
             "kind": "constraint" if parts["constraint"] else "decision",
             "severity": "hard" if parts["constraint"] else "soft", "anchors": [], "checks": [],
             "source": source, "confidence": "medium" if rejected else "low"}]


def _unbullet(s: str) -> str:
    return re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", s).strip()


# ----------------------------------------------------------------------------- diffs
def _deps(name: str, text: str) -> set[str]:
    out: set[str] = set()
    if not text:
        return out
    try:
        if name == "package.json":
            j = json.loads(text)
            for k in ("dependencies", "devDependencies", "peerDependencies"):
                out |= set((j.get(k) or {}).keys())
        elif name.startswith("requirements") and name.endswith(".txt"):
            for ln in text.splitlines():
                ln = ln.split("#")[0].strip()
                if ln and not ln.startswith("-"):
                    out.add(re.split(r"[<>=!~\[; ]", ln)[0].lower())
        elif name == "pyproject.toml":
            from ._compat import tomllib
            t = tomllib.loads(text)
            for dep in (t.get("project") or {}).get("dependencies") or []:
                out.add(re.split(r"[<>=!~\[; ]", dep)[0].lower())
            out |= {k.lower() for k in ((t.get("tool") or {}).get("poetry") or {}).get("dependencies", {}) if k != "python"}
        elif name == "go.mod":
            out |= set(re.findall(r"^\s*(?:require\s+)?([\w.\-]+/[\w.\-/]+)\s+v", text, re.M))
        elif name == "Cargo.toml":
            from ._compat import tomllib
            out |= set((tomllib.loads(text).get("dependencies") or {}).keys())
    except Exception:  # noqa: BLE001  a malformed manifest just yields no drafts
        return set()
    return out


_MANIFESTS = ("package.json", "pyproject.toml", "go.mod", "Cargo.toml")


def from_diff(root: Path, base: str) -> list[dict]:
    """Drafts for dependency adoptions and removals, and base-image changes, since `base`."""
    root = Path(root)
    changed = gitops._git(root, "diff", "--name-only", base, "--").splitlines()
    drafts = []
    for rel in changed:
        name = Path(rel).name
        if paths.problem(rel):
            continue
        is_manifest = name in _MANIFESTS or (name.startswith("requirements") and name.endswith(".txt"))
        cur_path = root / rel
        now = paths.read_text(cur_path) if cur_path.is_file() and paths.inside(root, cur_path) else ""
        before = gitops._git(root, "show", f"{base}:{rel}")
        if is_manifest:
            old, new = _deps(name, before), _deps(name, now or "")
            for dep in sorted(new - old):
                drafts.append({"title": f"Adopt {dep}", "choice": f"use {dep} (added in {rel})",
                               "rationale": "(why was it chosen? fill in before approving)", "rejected": [],
                               "kind": "decision", "severity": "soft", "anchors": [rel],
                               "checks": [f"present: {re.escape(dep)} in {rel}"], "source": f"diff {base}",
                               "confidence": "low"})
            for dep in sorted(old - new):
                drafts.append({"title": f"Stop using {dep}", "choice": f"{dep} was removed from {rel}",
                               "rationale": "(why was it removed? fill in before approving)",
                               "rejected": [{"text": dep, "reason": "(fill in)"}], "kind": "decision",
                               "severity": "soft", "anchors": [rel] if now else [],
                               "checks": [f"absent: {re.escape(dep)} in {rel}"] if now else [],
                               "source": f"diff {base}", "confidence": "low"})
        elif name.startswith("Dockerfile") and now:
            olds = set(re.findall(r"^FROM\s+(\S+)", before or "", re.M))
            news = set(re.findall(r"^FROM\s+(\S+)", now, re.M))
            for img in sorted(news - olds):
                drafts.append({"title": f"Base image {img.split('@')[0]}", "choice": f"build {rel} from {img}",
                               "rationale": "(why this image? fill in before approving)",
                               "rejected": [{"text": o, "reason": "(fill in)"} for o in sorted(olds - news)],
                               "kind": "decision", "severity": "soft", "anchors": [rel],
                               "checks": [f"present: ^FROM\\s+{re.escape(img)} in {rel}"],
                               "source": f"diff {base}", "confidence": "low"})
    return drafts
