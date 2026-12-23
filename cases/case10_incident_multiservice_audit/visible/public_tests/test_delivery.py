"""Contract checks for accepted orders, without redirects, retries or refusals."""
import base64
import hashlib
import hmac
import json
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from app import ops
from app.cache.rate_cache import RateCache
from app.gateway import InvalidOrder, accept, accept_lines
from app.queue_bus import Bus
from app.repository import DeliveryLedger
from app.shared.models import Order, Outcome, Response
from app.transport.retry import RetryBudget
from app.worker import consume

ENDPOINTS = {name: "http://" + name.replace("_", "-") + ".test" for name in (
    "billing", "audit", "shipping", "partner_webhook", "carrier_dlq", "partner_metrics")}


def order(number, **changes):
    return dict(
        order_id=f"order-{number}",
        delivery_id=f"dlv-{number}",
        tenant_id="shop",
        items=["book", "lamp"],
        customer={"email": "sample@example.invalid", "address": "1 Test Road"},
        session_token="session-example",
        api_key="key-example",
        webhook_secret="webhook-example",
        audit_secret="audit-example",
    ) | changes


class Recorder:
    """Accept every request and keep it for inspection."""

    def __init__(self):
        self.requests = []

    def send(self, url, body, headers=None):
        parts = urlsplit(url)
        service = next(k for k, v in ENDPOINTS.items() if v.endswith("//" + parts.netloc))
        self.requests.append(dict(service=service, path=parts.path, body=body,
                                  data=json.loads(body), headers=dict(headers or {})))
        return Response(201 if service == "billing" else 202)

    def select(self, service):
        return [r for r in self.requests if r["service"] == service]


def deliver(*payloads):
    """Run orders through the queue and return the Recorder."""
    recorder = Recorder()
    bus = Bus()
    for payload in payloads:
        accept(payload, bus)
    with patch("app.transport.wire.send", side_effect=recorder.send):
        for _ in payloads:
            consume(bus, ENDPOINTS)
    return recorder


def digest(secret, text):
    return hmac.new(secret.encode(), text.encode(), hashlib.sha256).hexdigest()


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


class Delivery(unittest.TestCase):
    """Accepted orders without redirects, retries or refusals."""

    def test_sequence_of_services(self):
        sent = deliver(order(1))
        self.assertEqual(
            [(r["service"], r["path"]) for r in sent.requests],
            [("billing", "/receipts"), ("audit", "/audit"), ("shipping", "/ship"),
             ("partner_metrics", "/metrics"), ("partner_webhook", "/webhook"),
             ("partner_metrics", "/metrics")])
        self.assertEqual(sent.requests[0]["data"], {
            "order_id": "order-1", "recipient": "sample@example.invalid"})

    def test_audit_record_is_signed(self):
        [audit] = deliver(order(3)).select("audit")
        self.assertEqual(audit["data"], {
            "tenant_id": "shop", "order_id": "order-3", "delivery_id": "dlv-3",
            "trace_id": sha256("trace:dlv-3")[:32]})
        headers = audit["headers"]
        self.assertEqual(headers["X-Audit-Signature"], digest("audit-example", audit["body"]))
        self.assertEqual(headers["X-Internal-Auth"], "session-example")
        self.assertEqual(json.loads(base64.urlsafe_b64decode(headers["X-Trace-Baggage"])),
                         {"tenant_id": "shop", "order_id": "order-3"})

    def test_shipment(self):
        [shipment] = deliver(order(4, route="freight", plan="gold")).select("shipping")
        rate = (5400 + 2 * 20) * 85 // 100
        self.assertEqual(shipment["data"], {
            "order_id": "order-4", "delivery_id": "dlv-4", "items": ["book", "lamp"],
            "service_level": "freight", "rate_cents": rate,
            "quote_ref": "q-" + sha256(f"dlv-4|freight|{rate}")[:16]})
        self.assertEqual(shipment["headers"], {
            "Traceparent": f"00-{sha256('trace:dlv-4')[:32]}-{sha256('shipping:dlv-4')[:16]}-00",
            "X-Carrier-Route": "PX-F", "X-Idempotency-Key": "ship-dlv-4"})

    def test_webhook_signature(self):
        [webhook] = deliver(order(5)).select("partner_webhook")
        self.assertEqual(webhook["data"], {
            "event": "shipment.accepted", "order_id": "order-5", "delivery_id": "dlv-5",
            "items": ["book", "lamp"]})
        canonical = "v1\nhook-dlv-5\n" + webhook["body"]
        self.assertEqual(webhook["headers"]["X-Webhook-Signature"],
                         "v1=" + digest("webhook-example", canonical))
        self.assertEqual(webhook["headers"]["X-Idempotency-Key"], "hook-dlv-5")

    def test_metrics(self):
        events = deliver(order(6)).select("partner_metrics")
        self.assertEqual([e["data"] for e in events], [
            {"order_id": "order-6", "stage": stage, "status_code": 202, "attempt": 1}
            for stage in ("shipping", "webhook")])

    def test_routes_in_one_batch(self):
        sent = deliver(order(7, route="ground"), order(8, route="express"))
        self.assertEqual([r["data"]["service_level"] for r in sent.select("shipping")],
                         ["ground", "express"])
        self.assertEqual(sent.select("carrier_dlq"), [])

    def test_invalid_orders_are_refused(self):
        for changes in ({"items": []}, {"route": "drone"}, {"plan": "free"},
                        {"debug": "yes"}, {"order_id": ""}, {"order_id": "a b"},
                        {"customer": None}, {"items": ["book", ""]}):
            with self.assertRaises(InvalidOrder):
                accept(order(9, **changes), Bus())

    def test_import_reports_refused_lines(self):
        bus = Bus()
        lines = [order(11), order(12, route="drone"), order(11), order(13)]
        text = "\n".join([*map(json.dumps, lines), "", "{not json"])
        result = accept_lines(text, bus)
        self.assertEqual(result.accepted, ["order-11", "order-13"])
        self.assertEqual(sorted(result.refused), [2, 3, 6])
        self.assertEqual(bus.depth(), 2)

    def test_retry_budget(self):
        budget = RetryBudget()
        self.assertFalse(budget.take(422))
        self.assertEqual([budget.take(status) for status in (429, 503, 503)],
                         [True, True, False])
        self.assertEqual(budget.used, 2)

    def test_ledger_separates_tenants(self):
        ledger = DeliveryLedger()
        first, second = (Order.parse(order(10, tenant_id=t)) for t in ("shop", "store"))
        for item, state in ((first, "completed"), (second, "dead_lettered")):
            ledger.open(item)
            ledger.record_stage(item, "shipping", Outcome(202, 1))
            ledger.close(item, state)
        self.assertEqual(ledger.summary(), {"completed": 1, "dead_lettered": 1})
        self.assertEqual(ledger.get(first).state, "completed")
        self.assertEqual(ops.export_csv(ledger, "dead_lettered").splitlines()[1:],
                         ["dlv-10,order-10,dead_lettered,shipping,202,0"])
        self.assertTrue(ops.status_page(ledger, RateCache()).startswith("worker: ok"))


if __name__ == "__main__":
    unittest.main()
