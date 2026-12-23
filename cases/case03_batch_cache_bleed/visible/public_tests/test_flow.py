import unittest
from unittest.mock import patch

from app.gateway import accept
from app.queue_bus import Bus
from app.worker import consume


class Flow(unittest.TestCase):
    def test_dispatch(self):
        bus = Bus()
        accept(dict(order_id="order-1", tenant_id="shop", items=["book"],
                    customer=dict(email="sample@example.invalid", address="desk"),
                    api_key="example", session_token="session"), bus)
        with patch("app.billing_service.send", return_value=(201, None)) as billing, \
             patch("app.shipping_client.send", return_value=(202, None)) as shipping:
            consume(bus, {"billing": "http://billing", "shipping": "http://carrier"})
        self.assertEqual(billing.call_args.args[1]["recipient"], "sample@example.invalid")
        self.assertEqual(shipping.call_args.args[1]["order_id"], "order-1")
        self.assertEqual(shipping.call_args.args[1]["lines"], [{"sku": "book", "quantity": 1}])
