"""Builders for the JSON bodies exchanged with other services."""
import base64
import json

from app.shared import signing


def dumps(data):
    """Serialize canonically: sorted keys and no optional whitespace."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"))


def encode(data):
    """Return a JSON value as URL-safe base64 for use in a header."""
    return base64.urlsafe_b64encode(dumps(data).encode()).decode()


def decode(text):
    """Reverse `encode`. Padding is optional."""
    return json.loads(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)))


def receipt(order):
    return {
        "order_id": order.order_id,
        "recipient": order.context.customer["email"],
    }


def audit_record(order):
    return {
        "tenant_id": order.context.tenant_id,
        "order_id": order.order_id,
        "delivery_id": order.delivery_id,
        "trace_id": signing.trace_id(order),
    }


def shipment(order, quote):
    """Return the order part of a shipment. The route adds its own fields."""
    return {
        "order_id": order.order_id,
        "delivery_id": order.delivery_id,
        "items": list(order.items),
        "rate_cents": quote.rate_cents,
        "quote_ref": quote.quote_ref,
    }


def webhook_event(order):
    return {
        "event": "shipment.accepted",
        "order_id": order.order_id,
        "delivery_id": order.delivery_id,
        "items": list(order.items),
    }


def metric(order, stage, status_code, attempt):
    return {
        "order_id": order.order_id,
        "stage": stage,
        "status_code": status_code,
        "attempt": attempt,
    }


def dead_letter(order, stage, outcome, reason_code):
    return {
        "order_id": order.order_id,
        "stage": stage,
        "reason_code": reason_code,
        "status_code": outcome.status,
        "attempt": outcome.attempt,
    }
