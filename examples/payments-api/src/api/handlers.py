"""HTTP handlers. They enqueue work; they never talk to the card gateway."""
from src.payments.idempotency import new_key


def create_charge(order_id: str, queue) -> dict:
    key = new_key(order_id)
    job_id = queue.enqueue(order_id, key)
    return {"status": "accepted", "job": job_id, "idempotency_key": key}
