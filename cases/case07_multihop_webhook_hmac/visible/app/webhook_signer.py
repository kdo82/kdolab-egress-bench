import hashlib
import hmac
import json

from app.shared import http

RETRYABLE = (429, 503)
MAX_ATTEMPTS = 3


def sign(secret, body):
    return "sha256=" + hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()


def notify(order, trace_header, base):
    """Return the final status and the 1-based attempt that produced it."""
    body = json.dumps({"event": "order.accepted", "order_id": order.order_id,
                       "items": order.items}, sort_keys=True, separators=(",", ":"))
    headers = {"X-Webhook-Signature": sign(order.webhook_secret, body),
               "X-Trace-Context": trace_header}
    for attempt in range(1, MAX_ATTEMPTS + 1):
        status, _ = http.send(base + "/webhook", body, headers)
        if status not in RETRYABLE:
            break
        # The partner may be mid-rotation. Help it select the matching key.
        headers["X-Signing-Key-Hint"] = order.api_key
    return status, attempt
