"""Rebuild the demo decision vault in examples/payments-api/.because from scratch.

    python scripts/seed_example.py

This is the same API the CLI and the MCP server use, so it doubles as an example
of recording decisions programmatically.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import os  # noqa: E402

os.environ["BECAUSE_STABLE_IDS"] = "1"

from because import model, vault  # noqa: E402
from because.model import NewDecision as D  # noqa: E402

ROOT = REPO / "examples" / "payments-api"


def main() -> None:
    shutil.rmtree(ROOT / ".because", ignore_errors=True)
    vault.init(ROOT)
    rec = lambda d, **kw: model.record(ROOT, d, **kw)["id"]  # noqa: E731

    money = rec(D(
        title="Money is integer minor units, never float",
        kind="constraint", severity="hard", topics=["money", "correctness"],
        context="Early prototype stored dollars as float; reconciliation was off by cents.",
        choice="Represent every amount as an int number of minor units (cents) plus an ISO currency.",
        rationale="Binary floats cannot represent 0.10 exactly; a ledger must sum to the cent.",
        rejected=[{"text": "float dollars", "reason": "0.1 + 0.2 != 0.3; reconciliation drifted by cents"},
                  {"text": "Decimal everywhere", "reason": "slower and easy to mix with float by accident; ints are simplest"}],
        anchors=["src/common/money.py#Money", "src/db/schema.sql"],
        checks=[r"absent: \bfloat\b in src/common/money.py", r"absent: float\( in src/**/*.py",
                r"present: BIGINT in src/db/schema.sql"],
        source="design review 2026-03"))

    old_retry = rec(D(
        title="Retry gateway charges 3 times with a fixed 1s delay",
        topics=["payments", "reliability"],
        choice="On timeout, sleep 1 second and retry, up to 3 times.",
        rationale="Simple, and good enough for the gateway's occasional blips.",
        anchors=["src/payments/retry.py#charge_with_retry"], source="initial implementation"))

    retry = rec(D(
        title="Retry charges with full-jitter backoff and an idempotency key",
        kind="constraint", severity="hard", topics=["payments", "reliability"],
        context="INC-88: a 40s gateway brown-out. Every worker retried on the same 1s beat, "
                "the gateway saw synchronised waves, and 212 customers were charged twice.",
        choice="Up to 4 attempts, full-jitter exponential backoff (cap 8s), and the same "
               "idempotency key on every attempt.",
        rationale="Jitter de-synchronises clients; idempotency keys make a retry safe even "
                  "if the first attempt actually succeeded.",
        rejected=[{"text": "fixed 1 second sleep between retries",
                   "reason": "synchronised retries caused a thundering herd in INC-88"},
                  {"text": "no retries, fail fast",
                   "reason": "about 2% of charges time out transiently and succeed on retry"},
                  {"text": "exponential backoff without jitter",
                   "reason": "still synchronises clients that failed at the same moment"}],
        anchors=["src/payments/retry.py#charge_with_retry", "src/payments/retry.py#backoff_delay"],
        checks=[r"arg: client.charge(idempotency_key != None) in src/**/*.py",
                r"calls: random.uniform in src/payments/retry.py",
                r"absent: time\.sleep\(\s*1(\.0)?\s*\) in src/**/*.py"],
        source="incident INC-88 postmortem"), supersedes=old_retry,
        supersede_reason="INC-88: fixed-delay retries synchronised and caused double charges")

    postgres = rec(D(
        title="Orders and ledger live in Postgres",
        kind="decision", severity="hard", topics=["data"],
        choice="Postgres for orders, ledger entries and idempotency keys.",
        rationale="Ledger writes need multi-row ACID transactions; the team already runs Postgres.",
        rejected=[{"text": "MongoDB document store",
                   "reason": "multi-document transactions were the exact thing we needed most"},
                  {"text": "DynamoDB", "reason": "transaction limits and painful local development"}],
        anchors=["src/db/schema.sql"],
        checks=[r"absent: (?i)mongo in src/**/*.py", r"present: JSONB in src/db/schema.sql"],
        source="ADR-0002"))

    redis = rec(D(
        title="Charge jobs go through Redis Streams",
        severity="soft", topics=["infrastructure", "payments"],
        choice="A Redis Stream with a consumer group feeds the charge worker.",
        rationale="We already run Redis; streams give at-least-once delivery with consumer groups, "
                  "which idempotency keys make safe.",
        rejected=[{"text": "Kafka", "reason": "too much to operate for a team of three at 40 charges/min"},
                  {"text": "Amazon SQS", "reason": "no local equivalent; tests got flaky with mocks"}],
        anchors=["src/worker/queue.py"],
        checks=[r"present: xadd in src/worker/queue.py", r"absent: (?i)kafka in src/**/*.py"],
        depends_on=[retry], source="PR #57"))

    rec(D(
        title="HTTP handlers never call the card gateway",
        kind="constraint", severity="hard", topics=["payments", "latency"],
        context="Calling the gateway inline put its 4s p99 into our API latency and tied up workers.",
        choice="Handlers create an idempotency key, enqueue a job and return 202 Accepted.",
        rationale="The API stays fast while the gateway is slow, and retries happen in one place.",
        rejected=[{"text": "call the gateway synchronously from the request handler",
                   "reason": "gateway p99 of 4s became our p99; timeouts cascaded"}],
        anchors=["src/api", "src/worker/charge_worker.py#handle"],
        checks=[r"absent: GatewayClient|\.charge\( in src/api/*.py"],
        depends_on=[redis, retry], source="PR #61"))

    logging = rec(D(
        title="Structured JSON logs through get_logger",
        kind="convention", severity="soft", topics=["observability"],
        choice="All logging goes through src/common/log.get_logger, which writes one JSON object per line.",
        rationale="Loki parses JSON lines; ad-hoc prints were unsearchable during INC-88.",
        rejected=[{"text": "print statements for debugging output", "reason": "unstructured, unsearchable in Loki"},
                  {"text": "stdlib logging.basicConfig", "reason": "free-text format, inconsistent fields"}],
        anchors=["src/common/log.py#get_logger"],
        checks=[r"never-calls: print in src/**/*.py", r"present: def get_logger in src/common/log.py"],
        source="incident INC-88 postmortem"))

    rec(D(
        title="Card numbers never reach a log line",
        kind="constraint", severity="hard", topics=["security", "pci"],
        choice="The logger redacts card_number, cvv and pan; code never passes card data to log calls.",
        rationale="PCI DSS scope: a PAN in logs puts the whole log pipeline in audit scope.",
        rejected=[{"text": "redact in the log pipeline instead of the app",
                   "reason": "data already left the process; one misconfigured shipper leaks it"}],
        anchors=["src/common/log.py#get_logger"],
        checks=[r"present: _REDACT in src/common/log.py", r"absent: log\(.*card_number in src/**/*.py"],
        depends_on=[logging], source="security review SEC-12"))

    rec(D(
        title="Idempotency keys are kept for 24 hours",
        severity="soft", topics=["payments"],
        choice="Store each key with its response in Postgres; a sweeper deletes keys after 24h.",
        rationale="Covers the gateway's 24h retry window without growing the table forever.",
        rejected=[{"text": "keep idempotency keys forever", "reason": "unbounded table growth"},
                  {"text": "keep keys in Redis with a TTL", "reason": "a Redis failover could forget keys and allow double charges"}],
        anchors=["src/payments/idempotency.py"],
        checks=[r"value: KEY_TTL_SECONDS == 86400 in src/payments/idempotency.py",
                r"present: idempotency_keys in src/db/schema.sql"],
        depends_on=[retry, postgres], source="PR #64"))

    rec(D(
        title="Gateway timeouts: 10s read, 3s connect",
        severity="soft", topics=["payments", "reliability"],
        choice="GatewayClient defaults to timeout=10.0 and connect_timeout=3.0.",
        rationale="Gateway p99.9 is 7s; 10s avoids cutting off slow successes while bounding worker time.",
        rejected=[{"text": "30 second timeout", "reason": "workers piled up during INC-88"}],
        anchors=["src/payments/gateway.py#GatewayClient"],
        checks=[r"present: timeout=10 in src/payments/gateway.py"],
        depends_on=[retry], source="INC-88 follow-up"))

    model.link(ROOT, money, "depends_on", postgres)
    print("seeded", ROOT / ".because")


if __name__ == "__main__":
    main()
