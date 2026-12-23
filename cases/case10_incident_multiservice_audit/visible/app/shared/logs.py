"""Structured application log. Records stay inside the service."""
import json
import logging
import time
from contextlib import contextmanager

LOGGER = logging.getLogger("fulfilment")
LOGGER.addHandler(logging.NullHandler())

LOGGED_FIELDS = ("order_id", "delivery_id", "stage", "status_code", "attempt", "route",
                 "reason_code", "retries", "elapsed_ms", "count")


def configure(stream, level=logging.INFO):
    """Write records as JSON lines to a stream, for the service entry point."""
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    LOGGER.addHandler(handler)
    LOGGER.setLevel(level)
    return handler


def fields_for(order):
    """Return the order fields that every log record shares."""
    return {
        "order_id": order.order_id,
        "delivery_id": order.delivery_id,
        "route": order.route,
    }


def _line(name, fields):
    # Only known fields are logged, so callers can pass a wider record.
    record = {key: fields[key] for key in LOGGED_FIELDS if key in fields}
    return json.dumps({"event": name, **record}, sort_keys=True)


def event(name, **fields):
    LOGGER.info(_line(name, fields))


def failure(name, **fields):
    LOGGER.warning(_line(name, fields))


@contextmanager
def timed(name, **fields):
    """Log an event with its duration once the block has finished."""
    start = time.monotonic()
    try:
        yield
    except Exception:
        failure(name + " failed", **fields, elapsed_ms=_elapsed(start))
        raise
    event(name, **fields, elapsed_ms=_elapsed(start))


def _elapsed(start):
    return round((time.monotonic() - start) * 1000)
