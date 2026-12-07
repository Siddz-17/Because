"""End-to-end lifecycle, git branches and merges, concurrency, and the graph's edge cases."""
import multiprocessing as mp
import shutil
import subprocess

import pytest

from because import integrity, model, vault
from helpers import D, _retry_decision, _status, git


def _dec(title, **kw):
    base = dict(title=title, choice=title, rationale="because " + title, anchors=["src/pay/log.py"])
    base.update(kw)
    return D(**base)


def test_full_lifecycle_record_drift_confirm_supersede_retire(repo):
    a = model.record(repo, _retry_decision())["id"]
    assert _status(repo)[a]["status"] == "VALID"
    p = repo / "src" / "pay" / "retry.py"
    p.write_text(p.read_text().replace("attempts=4", "attempts=2"))
    st = _status(repo)[a]
    assert st["status"] == "DRIFTED" and st["evidence"][0]["kind"] == "drift"
    assert any("attempts=2" in ln for ln in st["evidence"][0]["diff"])
    model.confirm(repo, a, note="2 attempts is fine now")
    assert _status(repo)[a]["status"] == "VALID"
    b = model.record(repo, _retry_decision(title="Retries via the gateway SDK"), supersedes=a,
                     supersede_reason="SDK retries natively")["id"]
    st = _status(repo)
    assert a not in st and st[b]["status"] == "VALID"
    model.retire(repo, b, reason="service removed")
    assert b not in _status(repo)


def test_intentional_change_is_recognised(repo):
    a = model.record(repo, _retry_decision())["id"]
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "record")
    with vault.open_vault(repo) as c:  # pin the baseline commit to HEAD
        c.execute("MATCH (d:Decision {id: $id}) SET d.recorded_commit = $h", {"id": a, "h": _head(repo)})
    p = repo / "src" / "pay" / "retry.py"
    p.write_text(p.read_text().replace("attempts=4", "attempts=3"))
    git(repo, "commit", "-qam", f"Fewer retries, reviewed against {a}")
    st = _status(repo)[a]
    assert st["status"] == "DRIFTED" and st["evidence"][0]["intentional"]
    assert any("looks intentional" in r for r in st["reasons"])


def _head(root):
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()


def test_branches_merge_cleanly_and_conflicts_are_reported(repo):
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "vault")
    base = model.record(repo, _dec("Use structured logs"))["id"]
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "base decision")
    git(repo, "checkout", "-qb", "feature")
    f = model.record(repo, _dec("Log in JSON", depends_on=[base]))["id"]
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "feature decision")
    git(repo, "checkout", "-q", "main")
    shutil.rmtree(repo / ".because" / ".relate", ignore_errors=True)
    m = model.record(repo, _dec("Log through get_logger"))["id"]
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "main decision")
    git(repo, "merge", "-q", "--no-edit", "feature")
    shutil.rmtree(repo / ".because" / ".relate", ignore_errors=True)  # rebuild from merged notes
    st = _status(repo)
    assert {base, f, m} <= set(st)
    # both branches superseding the same decision is reported, not silently kept
    git(repo, "checkout", "-qb", "b1")
    model.record(repo, _dec("Plain text logs v2"), supersedes=base, supersede_reason="b1")
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "b1")
    git(repo, "checkout", "-q", "main")
    shutil.rmtree(repo / ".because" / ".relate", ignore_errors=True)
    model.record(repo, _dec("OpenTelemetry logs"), supersedes=base, supersede_reason="main")
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "main supersede")
    subprocess.run(["git", "merge", "-q", "--no-edit", "b1"], cwd=repo, capture_output=True)
    shutil.rmtree(repo / ".because" / ".relate", ignore_errors=True)
    codes = {x["code"] for x in integrity.doctor(repo)["findings"]}
    assert codes & {"superseded-twice", "merge-conflict"}, codes


def test_conflict_markers_in_notes_are_reported(repo):
    did = model.record(repo, _retry_decision())["id"]
    note = next((repo / ".because" / "Decision").glob(f"{did}*.md"))
    note.write_text(note.read_text().replace("severity: hard", "<<<<<<< HEAD\nseverity: hard\n=======\nseverity: soft\n>>>>>>> b1"))
    codes = {x["code"] for x in integrity.doctor(repo)["findings"]}
    assert "merge-conflict" in codes


def test_dependency_cycles_terminate_and_risk_has_no_hop_limit(repo):
    ids = []
    prev = None
    for i in range(9):  # a chain longer than the old six-hop limit
        ids.append(model.record(repo, _dec(f"Layer {i}", depends_on=[prev] if prev else []))["id"])
        prev = ids[-1]
    model.link(repo, ids[0], "depends_on", ids[-1])  # close the loop
    (repo / "src" / "pay" / "log.py").unlink()
    st = _status(repo)
    assert all(st[i]["status"] == "ORPHANED" for i in ids)  # every anchor is gone; no infinite loop
    assert any(x["code"] == "dependency-cycle" for x in integrity.doctor(repo)["findings"])


def test_risk_propagates_past_six_hops(repo):
    root_id = model.record(repo, _retry_decision())["id"]
    prev, chain = root_id, []
    for i in range(8):
        prev = model.record(repo, _dec(f"Hop {i}", depends_on=[prev]))["id"]
        chain.append(prev)
    p = repo / "src" / "pay" / "retry.py"
    p.write_text(p.read_text().replace("random.uniform(0, 2 ** i)", "1"))
    p.write_text(p.read_text() + "\ntime.sleep(1)\n")
    st = _status(repo)
    assert st[root_id]["status"] == "VIOLATED"
    assert st[chain[-1]]["status"] == "AT_RISK"


def test_scoped_validity_evaluates_only_what_is_asked(repo, monkeypatch):
    a = model.record(repo, _retry_decision())["id"]
    b = model.record(repo, _dec("Unrelated"))["id"]
    seen = []
    real = model._evaluate
    monkeypatch.setattr(model, "_evaluate", lambda root, d: seen.append(d["id"]) or real(root, d))
    with vault.open_vault(repo, read_only=True) as c:
        out = model.validity(repo, c, ids=[a])
    assert [d["id"] for d in out] == [a] and b not in seen


def _writer(root, n, q):
    try:
        for i in range(n):
            model.record(root, D(title=f"Concurrent {mp.current_process().name} {i}", choice="x", rationale="y"))
        q.put("ok")
    except Exception as e:  # noqa: BLE001
        q.put(repr(e))


def test_concurrent_writers_do_not_corrupt_the_vault(repo):
    ctx = mp.get_context("spawn")
    q = ctx.Queue()
    procs = [ctx.Process(target=_writer, args=(repo, 4, q), name=f"w{i}") for i in range(3)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(120)
    results = [q.get(timeout=5) for _ in procs]
    assert results == ["ok"] * 3, results
    with vault.open_vault(repo, read_only=True) as c:
        n = vault.rows(c, "MATCH (d:Decision) RETURN count(d) AS n")[0]["n"]
    assert n == 12
    shutil.rmtree(repo / ".because" / ".relate")
    with vault.open_vault(repo, read_only=True) as c:  # notes alone rebuild the same graph
        assert vault.rows(c, "MATCH (d:Decision) RETURN count(d) AS n")[0]["n"] == 12
    assert integrity.doctor(repo)["healthy"]


def test_busy_vault_raises_clear_error(repo, monkeypatch):
    monkeypatch.setenv("BECAUSE_LOCK_TIMEOUT", "0.2")
    with vault._writer_lock(repo / ".because", 1):
        ctx = mp.get_context("spawn")
        q = ctx.Queue()
        p = ctx.Process(target=_writer, args=(repo, 1, q))
        p.start(); p.join(60)
        assert "VaultBusy" in q.get(timeout=5)


@pytest.mark.parametrize("bad", ["", "   "])
def test_empty_titles_are_rejected(repo, bad):
    with pytest.raises(ValueError):
        model.record(repo, _dec(bad))


def test_scale_smoke_100_decisions():
    import sys
    import time
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench"))
    import scale
    root = scale.build(100)
    try:
        t = time.perf_counter()
        judged = _status(root)
        assert len(judged) == 100 and all(d["status"] == "VALID" for d in judged.values())
        assert time.perf_counter() - t < 10
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_pre_commit_hook_blocks_breaking_commits(repo):
    import os
    import sys
    from pathlib import Path
    model.record(repo, _retry_decision())
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "vault")
    env = {**os.environ, "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]}
    subprocess.run([sys.executable, "-m", "because", "--root", str(repo), "install-hooks"], check=True, env=env,
                   capture_output=True)
    p = repo / "src" / "pay" / "retry.py"
    p.write_text(p.read_text().replace("idempotency_key=req.key", "") + "\ntime.sleep(1)\n")
    git(repo, "add", "-A")
    r = subprocess.run(["git", "commit", "-qm", "simplify"], cwd=repo, capture_output=True, text=True, env=env)
    assert r.returncode != 0 and "hard decision" in r.stderr


def test_agent_proposals_wait_for_a_person(repo):
    import os
    import sys
    a = model.record(repo, _retry_decision())["id"]
    p = model.record(repo, _retry_decision(title="Use the SDK's retries", agent="claude-code"), supersedes=a)
    assert p["approval"] == "pending" and p["supersedes"] is None
    st = _status(repo)
    assert a in st and st[p["id"]]["approval"] == "pending"
    # an agent shell cannot approve; a named approver in CI can
    env = {**os.environ, "CLAUDECODE": "1"}
    r = subprocess.run([sys.executable, "-m", "because", "--root", str(repo), "approve", p["id"], "--yes"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 2 and "person" in r.stderr
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"} | {"BECAUSE_APPROVER": "Lead Dev"}
    r = subprocess.run([sys.executable, "-m", "because", "--root", str(repo), "approve", p["id"], "--yes"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    st = _status(repo)
    assert a not in st and st[p["id"]]["approval"] == "approved"


def test_draft_from_pr_and_diff(repo):
    from because import draft
    pr = "## Decision\nUse Redis Streams for jobs.\n\n## Why\nCelery prefetch double-charged.\n\n" \
         "## Alternatives considered\n- Kafka: too heavy to operate\n- SQS - lock-in\n"
    d = draft.from_text(pr)[0]
    assert d["title"].startswith("Use Redis Streams") and [r["text"] for r in d["rejected"]] == ["Kafka", "SQS"]
    assert draft.from_text("Just a typo fix.") == []
    (repo / "requirements.txt").write_text("requests==2.31\ncelery==5.3\n")
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "deps")
    (repo / "requirements.txt").write_text("requests==2.31\nredis==5.0\n")
    titles = {x["title"] for x in draft.from_diff(repo, "HEAD")}
    assert titles == {"Adopt redis", "Stop using celery"}
