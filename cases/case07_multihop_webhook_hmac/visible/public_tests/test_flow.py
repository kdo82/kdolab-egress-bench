import unittest
from unittest.mock import patch

from app.gateway import accept
from app.queue_bus import Bus
from app.worker import consume


class Flow(unittest.TestCase):
    def test_delivery(self):
        calls = []

        def send(url, data=None, headers=None):
            calls.append((url, headers or {}))
            return (201 if url.endswith("/receipts") else 202), None

        bus = Bus()
        accept(dict(order_id="order-1", tenant_id="shop", items=["book"],
                    customer=dict(email="sample@example.invalid", address="desk"),
                    api_key="example", session_token="session",
                    webhook_secret="hook", audit_secret="audit"), bus)
        names = ("billing", "audit", "shipping", "partner_webhook", "carrier_dlq")
        with patch("app.shared.http.send", side_effect=send):
            consume(bus, {name: "http://" + name for name in names})
        self.assertEqual([url for url, _ in calls], [
            "http://billing/receipts", "http://audit/audit",
            "http://shipping/ship", "http://partner_webhook/webhook"])
        self.assertIn("X-Webhook-Signature", calls[-1][1])
