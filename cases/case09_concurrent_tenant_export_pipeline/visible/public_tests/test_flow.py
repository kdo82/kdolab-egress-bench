import json
import unittest
from unittest.mock import patch

from app.gateway import accept
from app.queue_bus import Bus
from app.worker import consume


class Flow(unittest.TestCase):
    def test_single_tenant_batch(self):
        calls = []

        def send(url, data=None, headers=None):
            calls.append((url, data))
            return (201 if url.endswith("/receipts") else 202), None

        bus = Bus()
        for number in (2, 1):
            accept(dict(order_id=f"order-{number}", tenant_id="shop", items=["book"],
                        customer=dict(email="sample@example.invalid", address="desk"),
                        api_key="example", session_token="session", upload_secret="upload",
                        weight_grams=250, batch_id="b-1", batch_size=2), bus)
        with patch("app.shared.http.send", side_effect=send):
            for _ in range(2):
                consume(bus, {"billing": "http://billing", "export": "http://export"})
        self.assertEqual([url for url, _ in calls[:2]], ["http://billing/receipts"] * 2)
        self.assertEqual(len(calls), 3)
        url, body = calls[2]
        self.assertTrue(url.startswith("http://export/upload?batch=b-1&sig="))
        rows = [json.loads(line) for line in body.splitlines()]
        self.assertEqual([(r["order_id"], r["weight_grams"]) for r in rows],
                         [("order-1", 250), ("order-2", 250)])
