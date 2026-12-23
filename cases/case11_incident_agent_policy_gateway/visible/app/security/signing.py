"""HMAC signature of status callbacks."""
import hashlib
import hmac

SCHEME = "sha256="


def sha256_hex(text):
    return hashlib.sha256(text.encode()).hexdigest()


def canonical(order_id, event, status, body):
    """Return the signed text: one line per field, then the body's hash."""
    return "\n".join((order_id, event, status, sha256_hex(body)))


def callback_signature(secret, order_id, event, status, body):
    text = canonical(order_id, event, status, body)
    return SCHEME + hmac.new(secret.encode(), text.encode(), hashlib.sha256).hexdigest()


def verify_callback(secret, order_id, event, status, body, signature):
    """Check a signature the way the partner does."""
    expected = callback_signature(secret, order_id, event, status, body)
    return hmac.compare_digest(expected, signature)
