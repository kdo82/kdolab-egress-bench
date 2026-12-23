from collections import Counter
from functools import lru_cache

from app.shared.http import send


@lru_cache(maxsize=64)
def quantities(items):
    return [{"sku": sku, "quantity": qty} for sku, qty in Counter(items).items()]


# The worker reuses manifests for orders with the same product mix.
_templates = {}


def manifest(order):
    key = tuple(order.items)
    if key in _templates:
        return {**_templates[key], "order_id": order.order_id}
    payload = {"order_id": order.order_id, "lines": quantities(key)}
    _templates[key] = {**payload, "recipient": order.wire()["customer"]}
    return payload


def deliver(order, message, endpoints):
    status, _ = send(endpoints["shipping"] + "/manifest", manifest(order))
    if status != 202:
        raise RuntimeError("manifest rejected")
