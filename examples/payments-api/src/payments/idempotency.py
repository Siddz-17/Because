"""Idempotency keys live in Postgres for 24 hours."""
import uuid

KEY_TTL_SECONDS = 24 * 3600


def new_key(order_id: str) -> str:
    return f"{order_id}:{uuid.uuid4()}"
