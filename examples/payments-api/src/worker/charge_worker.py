"""Consumes charge jobs and calls the gateway with retries."""
from src.payments.retry import charge_with_retry


def handle(job, client, load_request):
    request = load_request(job["order_id"])
    return charge_with_retry(client, request, idempotency_key=job["key"])
