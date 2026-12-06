"""Charging with retries. Read the decision vault before changing the policy."""
import random
import time

from src.common.log import get_logger

log = get_logger(__name__)


def backoff_delay(attempt: int, base: float = 0.2, cap: float = 8.0) -> float:
    """Full jitter: sleep a random amount between 0 and the exponential ceiling."""
    return random.uniform(0, min(cap, base * 2 ** attempt))


def charge_with_retry(client, request, idempotency_key: str, attempts: int = 4):
    for attempt in range(attempts):
        try:
            return client.charge(request, idempotency_key=idempotency_key)
        except TimeoutError:
            delay = backoff_delay(attempt)
            log("charge.retry", attempt=attempt, delay=round(delay, 3))
            time.sleep(delay)
    raise TimeoutError("gateway unavailable after retries")
