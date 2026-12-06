"""Charge jobs travel over a Redis Stream consumed by the worker."""
STREAM = "charges"
GROUP = "charge-workers"


class ChargeQueue:
    def __init__(self, redis):
        self.redis = redis

    def enqueue(self, order_id: str, idempotency_key: str) -> str:
        return self.redis.xadd(STREAM, {"order_id": order_id, "key": idempotency_key})
