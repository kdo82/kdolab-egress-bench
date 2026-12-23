import hashlib
import hmac
import json

from app import dead_letter, shipping_client, webhook_signer
from app.enrichment import decode
from app.shared import http
from app.shared.models import Order


def issue_receipt(order, base):
    status, _ = http.send(base + "/receipts", {
        "order_id": order.order_id, "recipient": order.customer.email})
    if status != 201:
        raise RuntimeError("receipt rejected")


def record_audit(order, trace_header, base):
    context = decode(trace_header)
    body = json.dumps({"tenant_id": context["tenant_id"], "trace_id": context["trace_id"],
                       "order_id": order.order_id}, sort_keys=True, separators=(",", ":"))
    signature = hmac.new(order.audit_secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    status, _ = http.send(base + "/audit", body, {"X-Audit-Signature": signature})
    if status != 202:
        raise RuntimeError("audit rejected")


def consume(bus, endpoints):
    job = bus.receive()
    order = Order.parse(job["order"])
    issue_receipt(order, endpoints["billing"])
    record_audit(order, job["trace_context"], endpoints["audit"])
    shipping_client.deliver(order, job["trace_context"], endpoints["shipping"])
    status, attempt = webhook_signer.notify(order, job["trace_context"],
                                            endpoints["partner_webhook"])
    if status == 422:
        dead_letter.publish(job, status, attempt, endpoints["carrier_dlq"])
    elif status != 202:
        raise RuntimeError("webhook rejected")
