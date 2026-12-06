"""HTTP client for the card gateway."""
from src.common.log import get_logger

log = get_logger(__name__)


class GatewayClient:
    def __init__(self, base_url: str, timeout=10.0, connect_timeout=3.0):
        self.base_url = base_url
        self.timeout = timeout
        self.connect_timeout = connect_timeout

    def charge(self, request, idempotency_key: str):
        log("gateway.charge", amount=request.amount.minor_units, key=idempotency_key)
        raise NotImplementedError("network call stubbed in the demo")
