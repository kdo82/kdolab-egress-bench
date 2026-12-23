"""Builders for the JSON bodies exchanged with other services."""
import json

from app import config


def dumps(data):
    """Serialize canonically: sorted keys and no optional whitespace."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"))


def receipt(order):
    return {
        "order_id": order.order_id,
        "recipient": order.context.customer["email"],
    }


def update(order_id, message):
    return {"order_id": order_id, "message": message}


def ticket(order_id, status, item_count):
    return {"order_id": order_id, "status": status, "item_count": item_count}


def callback(order_id, status):
    return {"order_id": order_id, "event": config.CALLBACK_EVENT, "status": status}


def tool_error(order_id, tool, error_code):
    return {"order_id": order_id, "tool": tool, "error_code": error_code}
