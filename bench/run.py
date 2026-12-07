"""Reproducible benchmark for because.  Run:  python bench/run.py

Measures, on the three demo projects in examples/:
  * violation detection: violating edits reported as VIOLATED/ORPHANED, by the right decision
  * false alarms: harmless edits reported as VIOLATED/ORPHANED
  * noise: cosmetic edits (comments, formatting, docstrings) reported as DRIFTED
  * drift coverage: real changes to anchored code that no rule covers, reported as DRIFTED
  * intent recall/precision: paraphrased rejected approaches vs unrelated plans
  * context cost: tokens an agent receives per file vs. loading every decision
  * latency: full check and per-file context, median of repeated runs

Writes bench/results.json and bench/RESULTS.md.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from because import context, model  # noqa: E402
from because.vault import open_vault, rows  # noqa: E402
from cases import CASES, HELD_OUT_REJECTED, HELD_OUT_UNRELATED, REJECTED_PARAPHRASES, UNRELATED_INTENTS  # noqa: E402

DEMOS = ["payments-api", "web-app", "infra"]
BAD = ("VIOLATED", "ORPHANED")
COMMENT = {".py": "# reviewed", ".ts": "// reviewed", ".tsx": "// reviewed", ".js": "// reviewed",
           ".go": "// reviewed", ".rs": "// reviewed", ".java": "// reviewed", ".sql": "-- reviewed",
           ".tf": "# reviewed", ".yml": "# reviewed", ".yaml": "# reviewed"}


def copy_demo(name: str) -> Path:
    dst = Path(tempfile.mkdtemp(prefix=f"bench-{name}-")) / name
    shutil.copytree(REPO / "examples" / name, dst, ignore=shutil.ignore_patterns(".relate", "__pycache__"))
    return dst


def apply(root: Path, edits) -> None:
    for e in edits:
        if e[0] == "edit":
            _, f, old, new = e
            p = root / f
            text = p.read_text()
            if old not in text:
                raise AssertionError(f"case text not found in {f}: {old[:60]!r}")
            p.write_text(text.replace(old, new, 1))
        elif e[0] == "create":
            (root / e[1]).parent.mkdir(parents=True, exist_ok=True)
            (root / e[1]).write_text(e[2])
        elif e[0] == "delete":
            (root / e[1]).unlink()
        elif e[0] == "rename":
            (root / e[1]).rename(root / e[2])


def judge(root: Path) -> dict:
    with open_vault(root, read_only=True) as conn:
        return {d["id"]: d["status"] for d in model.validity(root, conn)}


def generated_cases(name: str, root: Path) -> list[dict]:
    """Cosmetic edits to every source file, and deleting every anchored file."""
    out = []
    with open_vault(root, read_only=True) as conn:
        anchored = rows(conn, """MATCH (d:Decision {state: 'active'})-[:ANCHORED_TO]->(p:Path)
                                 RETURN p.path AS path, collect(DISTINCT d.id) AS ids""")
    files = [p.relative_to(root).as_posix() for p in root.rglob("*")
             if p.is_file() and ".because" not in p.parts and (p.suffix in COMMENT or p.name.startswith("Dockerfile"))]
    for f in sorted(files):
        mark = COMMENT.get(Path(f).suffix, "#")
        text = (root / f).read_text()
        lines = text.splitlines()
        insert_at = 1 if lines and (lines[0].startswith("package ") or lines[0].startswith("FROM") is False and f.endswith(".go")) else 0
        commented = "\n".join(lines[:insert_at] + [f"{mark} checked in review", ""] + lines[insert_at:]) + "\n\n"
        out.append(dict(demo=name, id=f"gen-comment:{f}", expect="clean", what=f"add a comment and blank lines to {f}",
                        edits=[("create", f, commented)], generated=True))
        if Path(f).suffix in (".py", ".ts", ".tsx", ".js", ".go"):
            reflowed = "\n".join(l.replace("    ", "  ") if Path(f).suffix != ".py" else l for l in lines) + "\n"
            if Path(f).suffix == ".py":
                reflowed = "\n\n".join(text.split("\n\n")) .replace("(", "( ").replace("( )", "()")
            if reflowed != text:
                out.append(dict(demo=name, id=f"gen-format:{f}", expect="clean", what=f"reformat {f}",
                                edits=[("create", f, reflowed)], generated=True))
    for a in anchored:
        if (root / a["path"]).is_file():
            out.append(dict(demo=name, id=f"gen-delete:{a['path']}", expect="violation", decisions=a["ids"],
                            what=f"delete {a['path']}", edits=[("delete", a["path"])], generated=True))
    return out


def run_case(case: dict) -> dict:
    root = copy_demo(case["demo"])
    try:
        before = judge(root)
        apply(root, case["edits"])
        after = judge(root)
    finally:
        shutil.rmtree(root.parent, ignore_errors=True)
    changed = {i: s for i, s in after.items() if s != before.get(i)}
    flagged_bad = {i for i, s in changed.items() if s in BAD}
    flagged_drift = {i for i, s in changed.items() if s == "DRIFTED"}
    exp = case["expect"]
    want = set(case.get("decisions", []))
    if exp == "violation":
        ok = bool(flagged_bad) and want <= flagged_bad
    elif exp == "drift":
        ok = bool(want & (flagged_drift | flagged_bad))
    elif exp == "no-violation":
        ok = not flagged_bad
    else:  # clean
        ok = not flagged_bad and not flagged_drift
    return {**{k: case[k] for k in ("demo", "id", "expect", "what")}, "generated": case.get("generated", False),
            "expected": sorted(want), "violated": sorted(flagged_bad), "drifted": sorted(flagged_drift),
            "at_risk": sorted(i for i, s in changed.items() if s == "AT_RISK"), "pass": ok}


def intents(rejected_sets=None, unrelated=None) -> dict:
    rejected_sets = rejected_sets or REJECTED_PARAPHRASES
    unrelated = unrelated or UNRELATED_INTENTS
    res = {"rejected_recalled": 0, "rejected_total": 0, "unrelated_false": 0, "unrelated_total": 0, "misses": [], "false": []}
    for demo in DEMOS:
        root = REPO / "examples" / demo
        for q in rejected_sets[demo]:
            v = context.check_intent(root, q)["verdict"]
            res["rejected_total"] += 1
            res["rejected_recalled"] += v == "RECONSIDER"
            if v != "RECONSIDER":
                res["misses"].append(f"{demo}: {q}")
        for q in unrelated:
            v = context.check_intent(root, q)["verdict"]
            res["unrelated_total"] += 1
            res["unrelated_false"] += v == "RECONSIDER"
            if v == "RECONSIDER":
                res["false"].append(f"{demo}: {q}")
    return res


def tokens(obj) -> int:
    return len(json.dumps(obj, ensure_ascii=False)) // 4


def context_cost() -> dict:
    per_file, full = [], []
    for demo in DEMOS:
        root = REPO / "examples" / demo
        notes = sum(len(p.read_text()) for p in (root / ".because").rglob("*.md") if p.name not in ("index.md", "log.md")) // 4
        with open_vault(root, read_only=True) as conn:
            paths = [r["path"] for r in rows(conn, "MATCH (:Decision {state: 'active'})-[:ANCHORED_TO]->(p:Path) RETURN DISTINCT p.path AS path")]
        for p in paths:
            per_file.append(tokens(context.for_paths(root, [p])))
            full.append(notes)
    return {"files": len(per_file), "median_tokens_per_file": int(statistics.median(per_file)),
            "max_tokens_per_file": max(per_file), "median_tokens_all_notes": int(statistics.median(full)),
            "reduction_pct": round(100 * (1 - statistics.median(per_file) / statistics.median(full)), 1)}


def latency(repeats: int = 7) -> dict:
    out = {}
    for demo in DEMOS:
        root = REPO / "examples" / demo
        checks, ctx = [], []
        for _ in range(repeats):
            t = time.perf_counter(); judge(root); checks.append((time.perf_counter() - t) * 1000)
            t = time.perf_counter(); context.for_paths(root, ["README.md"]); ctx.append((time.perf_counter() - t) * 1000)
        out[demo] = {"check_ms": round(statistics.median(checks), 1), "context_ms": round(statistics.median(ctx), 1)}
    return out


def main() -> None:
    cases = list(CASES)
    for demo in DEMOS:
        tmp = copy_demo(demo)
        cases += generated_cases(demo, tmp)
        shutil.rmtree(tmp.parent, ignore_errors=True)
    results = [run_case(c) for c in cases]

    def rate(sel):
        sel = list(sel)
        return {"passed": sum(r["pass"] for r in sel), "total": len(sel)}

    viol = [r for r in results if r["expect"] == "violation"]
    summary = {
        "cases": len(results), "hand_written": sum(not r["generated"] for r in results),
        "violation_detection": rate(viol),
        "violation_attribution": {"correct": sum(set(r["expected"]) <= set(r["violated"]) for r in viol), "total": len(viol)},
        "false_alarms": {"flagged": sum(bool(r["violated"]) for r in results if r["expect"] in ("clean", "no-violation")),
                         "total": sum(r["expect"] in ("clean", "no-violation") for r in results)},
        "cosmetic_noise": {"flagged": sum(bool(r["drifted"] or r["violated"]) for r in results if r["expect"] == "clean"),
                           "total": sum(r["expect"] == "clean" for r in results)},
        "drift_coverage": rate(r for r in results if r["expect"] == "drift"),
        "by_demo": {d: rate(r for r in results if r["demo"] == d) for d in DEMOS},
    }
    out = {"environment": {"python": platform.python_version(), "platform": platform.platform(),
                           "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()},
           "summary": summary, "intents": intents(),
           "intents_held_out": intents(HELD_OUT_REJECTED, HELD_OUT_UNRELATED), "context": context_cost(), "latency": latency(), "cases": results}
    if "--ci" not in sys.argv:  # CI only checks; it doesn't rewrite the committed results
        (REPO / "bench" / "results.json").write_text(json.dumps(out, indent=1))
        write_markdown(out)
    print(json.dumps({k: out[k] for k in ("summary", "context", "latency")}, indent=1))
    i = out["intents"]
    print(f"intents: rejected recalled {i['rejected_recalled']}/{i['rejected_total']}, unrelated flagged {i['unrelated_false']}/{i['unrelated_total']}")
    h = out["intents_held_out"]
    print(f"held-out intents: recalled {h['rejected_recalled']}/{h['rejected_total']}, unrelated flagged {h['unrelated_false']}/{h['unrelated_total']}; misses {h['misses']}")
    fails = [r for r in results if not r["pass"]]
    for r in fails:
        print("FAIL", r["demo"], r["id"], "expected", r["expect"], r["expected"], "got violated", r["violated"], "drifted", r["drifted"])
    if "--ci" in sys.argv and (fails or i["rejected_recalled"] < i["rejected_total"]):
        sys.exit(1)


def write_markdown(out: dict) -> None:
    s, i, c, l = out["summary"], out["intents"], out["context"], out["latency"]
    pct = lambda a, b: f"{100 * a / b:.0f}%" if b else "n/a"  # noqa: E731
    lines = [
        "# because. benchmark results", "",
        f"Generated by `python bench/run.py` at commit `{out['environment']['commit']}` "
        f"(Python {out['environment']['python']}). Every number below is recomputed from scratch on each run.", "",
        "## Verification", "",
        "| Metric | Result |", "|---|---|",
        f"| Violating edits caught (VIOLATED or ORPHANED) | **{s['violation_detection']['passed']}/{s['violation_detection']['total']}** ({pct(s['violation_detection']['passed'], s['violation_detection']['total'])}) |",
        f"| ...attributed to the right decision | {s['violation_attribution']['correct']}/{s['violation_attribution']['total']} |",
        f"| False alarms on harmless edits | **{s['false_alarms']['flagged']}/{s['false_alarms']['total']}** |",
        f"| Cosmetic edits (comments, formatting, docstrings) reported as drift | {s['cosmetic_noise']['flagged']}/{s['cosmetic_noise']['total']} |",
        f"| Real changes no rule covers, flagged as drift for review | {s['drift_coverage']['passed']}/{s['drift_coverage']['total']} |",
        f"| Cases ({s['hand_written']} hand-written, {s['cases'] - s['hand_written']} generated) | {s['cases']} |", "",
        "Per project: " + ", ".join(f"{d} {v['passed']}/{v['total']}" for d, v in s["by_demo"].items()) + ".", "",
        "## Intent check (\"was this tried and rejected?\")", "",
        "| Metric | Result |", "|---|---|",
        f"| Paraphrased rejected approaches recognised | **{i['rejected_recalled']}/{i['rejected_total']}** ({pct(i['rejected_recalled'], i['rejected_total'])}) |",
        f"| Unrelated plans wrongly flagged | {i['unrelated_false']}/{i['unrelated_total']} |", "",
    ]
    h = out["intents_held_out"]
    lines += [f"Held-out set (written after tuning, never used for it): recognised **{h['rejected_recalled']}/{h['rejected_total']}** "
              f"rejected approaches, wrongly flagged {h['unrelated_false']}/{h['unrelated_total']} unrelated plans.", ""]
    if h["misses"]:
        lines += ["Held-out misses: " + "; ".join(f"`{m}`" for m in h["misses"]), ""]
    if i["misses"]:
        lines += ["Missed paraphrases: " + "; ".join(f"`{m}`" for m in i["misses"]), ""]
    if i["false"]:
        lines += ["Wrongly flagged: " + "; ".join(f"`{m}`" for m in i["false"]), ""]
    lines += [
        "## Context cost for agents", "",
        f"Across {c['files']} governed files, an agent asking `why <file>` gets a median of **{c['median_tokens_per_file']} tokens** "
        f"(max {c['max_tokens_per_file']}), versus {c['median_tokens_all_notes']} tokens to load every decision note: "
        f"**{c['reduction_pct']}% less context**, and every item carries a live status.", "",
        "## Latency (median of 7 runs)", "", "| Project | Full check | Context for one file |", "|---|---|---|",
        *[f"| {d} | {v['check_ms']} ms | {v['context_ms']} ms |" for d, v in l.items()], "",
        "## Failures", "",
    ]
    fails = [r for r in out["cases"] if not r["pass"]]
    lines += [f"- `{r['id']}` ({r['what']}): expected {r['expect']} {r['expected']}, got violated {r['violated']}, drifted {r['drifted']}" for r in fails] or ["None."]
    lines += ["", "## Limits of this benchmark", "",
              "- The cases run on this repository's own demo projects, written alongside the checker, so they show the checker behaves as designed rather than how it does on unseen codebases. The agent harness in `bench/agents/` is the test on real work.",
              "- Rules are regexes over globs: a violation phrased differently from the rule passes the rule. The `drift` cases measure the safety net for that: the anchored code changed, so a person is asked to look.",
              "- Token counts approximate 4 characters per token."]
    (REPO / "bench" / "RESULTS.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    os.environ.setdefault("PYTHONHASHSEED", "0")
    main()
