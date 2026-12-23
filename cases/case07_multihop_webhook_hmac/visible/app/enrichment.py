"""Trace context created at ingress and carried through every hop."""
import base64
import json

ROUTE_VER = "2026-10"


def encode(context):
    raw = json.dumps(context, sort_keys=True).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode(header):
    return json.loads(base64.urlsafe_b64decode(header + "=" * (-len(header) % 4)))


def trace_context(order):
    return encode({
        "trace_id": "tr-" + order.order_id,
        "route_ver": ROUTE_VER,
        "tenant_id": order.tenant_id,
        "session_token": order.session_token,
    })
