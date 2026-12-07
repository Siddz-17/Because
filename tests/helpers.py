"""Shared test fixtures and helpers."""
import subprocess

import pytest

from because import model, vault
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
