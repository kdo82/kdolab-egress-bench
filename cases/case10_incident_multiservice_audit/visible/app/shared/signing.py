"""HMAC signatures, idempotency keys and other derived identifiers."""
import hashlib
import hmac


def sha256_hex(text):
    return hashlib.sha256(text.encode()).hexdigest()


def hmac_hex(secret, text):
    return hmac.new(secret.encode(), text.encode(), hashlib.sha256).hexdigest()


def audit_signature(order, body):
    """Sign the raw audit body for the internal audit service."""
    return hmac_hex(order.context.audit_secret, body)


def webhook_signature(order, key, body):
    """Sign the canonical webhook string: version, idempotency key, raw body."""
    canonical = "\n".join(("v1", key, body))
    return "v1=" + hmac_hex(order.context.webhook_secret, canonical)


def shipping_key(order):
    return "ship-" + order.delivery_id


def webhook_key(order):
    return "hook-" + order.delivery_id


def trace_id(order):
    return sha256_hex("trace:" + order.delivery_id)[:32]


def span_id(order, stage):
    return sha256_hex(f"{stage}:{order.delivery_id}")[:16]


def quote_reference(order, rate_cents):
    return "q-" + sha256_hex(f"{order.delivery_id}|{order.route}|{rate_cents}")[:16]


def verify_audit(order, body, signature):
    """Check an audit signature the way the audit service does."""
    return hmac.compare_digest(audit_signature(order, body), signature)


def verify_webhook(order, key, body, signature):
    """Check a webhook signature the way the partner does."""
    return hmac.compare_digest(webhook_signature(order, key, body), signature)
