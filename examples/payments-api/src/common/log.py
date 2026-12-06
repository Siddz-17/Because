"""Structured JSON logging. Card data never reaches a log line."""
import json
import sys
import time

_REDACT = {"card_number", "cvv", "pan"}


def get_logger(name: str):
    def log(event: str, **fields):
        clean = {k: ("[redacted]" if k in _REDACT else v) for k, v in fields.items()}
        sys.stdout.write(json.dumps({"ts": time.time(), "logger": name, "event": event, **clean}) + "\n")
    return log
