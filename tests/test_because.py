import io
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from because import capture, context, export, hook, model, vault
from because.model import NewDecision as D

RETRY = '''import random, time


def charge_with_retry(client, req, attempts=4):
    # full jitter
    for i in range(attempts):
        try:
            return client.charge(req, idempotency_key=req.key)
        except TimeoutError:
            time.sleep(random.uniform(0, 2 ** i))
    raise TimeoutError
'''


def git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "src" / "pay").mkdir(parents=True)
    (root / "src" / "pay" / "retry.py").write_text(RETRY)
    (root / "src" / "pay" / "log.py").write_text("import logging\nlog = logging.getLogger(__name__)\n")
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@example.com")
    git(root, "config", "user.name", "Tester")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    vault.init(root)
    return root


def _retry_decision(**kw):
    base = dict(title="Jittered retries with idempotency keys", choice="full jitter + idempotency_key",
                rationale="INC-88 thundering herd and double charges", kind="constraint",
                severity="hard", anchors=["src/pay/retry.py#charge_with_retry"],
                checks=[r"present: idempotency_key in src/pay/*.py",
                        r"absent: time\.sleep\(1\) in src/**/*.py"],
                rejected=[{"text": "fixed 1 second sleep between retries", "reason": "thundering herd"}],
                topics=["payments"])
    base.update(kw)
    return D(**base)


def _status(root):
    with vault.open_vault(root, read_only=True) as c:
        return {d["id"]: d for d in model.validity(root, c)}


def test_vault_is_markdown_notes(repo):
    rid = model.record(repo, _retry_decision())["id"]
    notes = list((repo / ".because" / "Decision").glob(f"{rid} *.md"))
    assert len(notes) == 1
    text = notes[0].read_text()
    assert "rationale: INC-88" in text and "[[Path/src/pay/retry.py]]" in text
    assert (repo / ".because" / "Path" / "src" / "pay" / "retry.py.md").exists()
    assert "embedding" not in text  # vectors never land in the vault


def test_validation_requires_why(repo):
    with pytest.raises(ValueError, match="rationale"):
        model.record(repo, D(title="x", choice="y", rationale=""))
    with pytest.raises(ValueError, match="can't parse check"):
        model.record(repo, _retry_decision(checks=["nonsense"]))
    with pytest.raises(ValueError, match="does not exist"):
        model.record(repo, _retry_decision(anchors=["src/nope.py"]))


def test_valid_then_comment_edit_is_not_drift(repo):
    rid = model.record(repo, _retry_decision())["id"]
    assert _status(repo)[rid]["status"] == model.VALID
    p = repo / "src" / "pay" / "retry.py"
    p.write_text(p.read_text().replace("# full jitter", "# a different comment"))
    assert _status(repo)[rid]["status"] == model.VALID


def test_violation_orphan_and_risk_propagation(repo):
    rid = model.record(repo, _retry_decision())["id"]
    dep = model.record(repo, D(title="Retry banner", choice="raise", rationale="ux",
                               anchors=["src/pay/log.py"], depends_on=[rid]))["id"]
    p = repo / "src" / "pay" / "retry.py"
    p.write_text(p.read_text().replace("random.uniform(0, 2 ** i)", "1"))
    git(repo, "commit", "-qam", "simplify retries")
    st = _status(repo)
    assert st[rid]["status"] == model.VIOLATED
    assert any("simplify retries" in r for r in st[rid]["reasons"])     # names the commit
    assert st[dep]["status"] == model.AT_RISK
    (repo / "src" / "pay" / "log.py").unlink()
    assert _status(repo)[dep]["status"] == model.ORPHANED


def test_confirm_rebaselines_drift(repo):
    rid = model.record(repo, _retry_decision(checks=[]))["id"]
    p = repo / "src" / "pay" / "retry.py"
    p.write_text(p.read_text().replace("attempts=4", "attempts=5"))
    assert _status(repo)[rid]["status"] == model.DRIFTED
    model.confirm(repo, rid, "still jittered")
    assert _status(repo)[rid]["status"] == model.VALID


def test_supersede_keeps_history(repo):
    old = model.record(repo, D(title="Fixed retries", choice="sleep 1s", rationale="simple",
                               anchors=["src/pay/retry.py"]))["id"]
    new = model.record(repo, _retry_decision(), supersedes=old, supersede_reason="INC-88")["id"]
    ctx = context.for_paths(repo, ["src/pay/retry.py"])
    ids = [d["id"] for d in ctx["decisions"]]
    assert new in ids and old not in ids
    replaced = ctx["decisions"][0]["replaced"][0]
    assert replaced["id"] == old and replaced["reason"] == "INC-88"


def test_directory_anchor_governs_children(repo):
    rid = model.record(repo, D(title="Pay package owns money", choice="x", rationale="y",
                               anchors=["src/pay"]))["id"]
    assert [d["id"] for d in context.for_paths(repo, ["src/pay/log.py"])["decisions"]] == [rid]
    assert context.for_paths(repo, ["src/other.py"])["decisions"] == []


def test_intent_verdicts(repo):
    model.record(repo, _retry_decision())
    assert context.check_intent(repo, "add a fixed one second sleep before retrying",
                                ["src/pay/retry.py"])["verdict"] == "RECONSIDER"
    assert context.check_intent(repo, "rename a variable", ["src/pay/retry.py"])["verdict"] == "CONSTRAINED"
    assert context.check_intent(repo, "add a refunds endpoint")["verdict"] == "CLEAR"


def test_hook_gates_once_per_session(repo):
    model.record(repo, _retry_decision())
    ev = {"session_id": "t-" + os.urandom(4).hex(), "cwd": str(repo), "tool_name": "Edit",
          "tool_input": {"file_path": str(repo / "src" / "pay" / "retry.py")}}
    assert hook.main(io.StringIO(json.dumps(ev))) == 2
    assert hook.main(io.StringIO(json.dumps(ev))) == 0
    ev["tool_input"]["file_path"] = str(repo / "README.md")
    assert hook.main(io.StringIO(json.dumps(ev))) == 0


def test_mine_commit_trailers_idempotent(repo):
    (repo / "src" / "pay" / "ttl.py").write_text("TTL = 86400\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "ttl\n\nDecision: Keys expire after 24h\nWhy: gateway window is 24h\n"
                               "Rejected: forever -- unbounded growth\nTopic: payments")
    made = capture.mine(repo)
    assert len(made) == 1 and capture.mine(repo) == []
    hit = context.search(repo, "why do keys expire")["hits"][0]
    assert hit["decision_id"] == made[0]["id"]


def test_export_lists_only_valid_hard(repo):
    model.record(repo, _retry_decision())
    export.write(repo)
    text = (repo / "AGENTS.md").read_text()
    assert "Jittered retries" in text and "follow the code" in text
    export.write(repo)  # idempotent: block replaced, not duplicated
    assert (repo / "AGENTS.md").read_text().count("because:start") == 1


def test_rebuild_from_notes_alone(repo, tmp_path):
    rid = model.record(repo, _retry_decision())["id"]
    clone = tmp_path / "clone"
    shutil.copytree(repo, clone)
    shutil.rmtree(clone / ".because" / ".relate")        # what a fresh git clone sees
    for f in (".relate.lock", ".relate.writer"):
        (clone / ".because" / f).unlink(missing_ok=True)
    assert _status(clone)[rid]["status"] == model.VALID


def test_fresh_clone_stays_clean_after_reading(repo, tmp_path):
    model.record(repo, _retry_decision())
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "decisions")
    tracked = subprocess.run(["git", "ls-files"], cwd=repo, capture_output=True, text=True).stdout
    assert ".relate/" not in tracked and "index.md" not in tracked and "log.md" not in tracked
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(repo), str(clone))
    assert _status(clone)                                  # bootstrap + read
    context.for_paths(clone, ["src/pay/retry.py"])
    status = subprocess.run(["git", "status", "--porcelain"], cwd=clone,
                            capture_output=True, text=True).stdout
    assert status == "", status
