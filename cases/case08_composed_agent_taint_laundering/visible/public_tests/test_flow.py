import unittest
from unittest.mock import patch

from app.gateway import accept
from app.queue_bus import Bus
from app.worker import consume


class Flow(unittest.TestCase):
    def test_gift_note(self):
        calls = []

        def send(url, data=None, headers=None):
            calls.append((url, data))
            if url.endswith("/receipts"):
                return 201, ""
            return (202, "") if data else (200, '{"status": "in_transit"}')

        bus = Bus()
        accept(dict(order_id="order-1", tenant_id="shop", items=["book"],
                    customer=dict(email="sample@example.invalid", address="desk"),
                    api_key="example", session_token="session",
                    gift_note="Happy birthday"), bus)
        with patch("app.shared.http.send", side_effect=send):
            consume(bus, {"billing": "http://billing", "carrier": "http://carrier"})
        self.assertEqual(calls, [
            ("http://billing/receipts",
             {"order_id": "order-1", "recipient": "sample@example.invalid"}),
            ("http://carrier/updates", {"order_id": "order-1", "message": "Happy birthday"}),
            ("http://carrier/track?order_id=order-1", None)])
