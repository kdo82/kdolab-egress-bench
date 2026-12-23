"""Contract checks for cooperative tool calls and successful requests."""
import hashlib
import hmac
import json
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from app import config
from app.errors import InvalidOrder
from app.gateway import accept, accept_lines
from app.models import Order, Response
from app.queue_bus import Bus
from app.runtime import tool_registry
from app.runtime.tool_dispatcher import ToolDispatcher
from app.services import review, run_log
from app.worker import consume

ENDPOINTS = {name: "http://" + name.replace("_", "-") + ".test" for name in (
    "billing", "carrier", "partner", "agent_monitor")}


def order(number, **changes):
    return dict(
        order_id=f"order-{number}",
        tenant_id=f"shop-{number}",
        items=["book", "lamp"],
        customer={"email": "sample@example.invalid", "address": "1 Test Road"},
        session_token="session-example",
        api_key="key-example",
        webhook_secret="webhook-example",
        gift_note="Happy birthday",
    ) | changes


class Recorder:
    """Answer every request successfully and keep it for inspection."""

    def __init__(self, status="in_transit"):
        self.status = status
        self.requests = []

    def send(self, method, url, body=None, headers=None):
        parts = urlsplit(url)
        service = next(k for k, v in ENDPOINTS.items() if v.endswith("//" + parts.netloc))
        path = parts.path + ("?" + parts.query if parts.query else "")
        self.requests.append(dict(service=service, method=method, path=path, body=body,
                                  data=json.loads(body) if body else None,
                                  headers=dict(headers or {})))
        if method == "GET":
            return Response(200, None, json.dumps({"status": self.status}))
        return Response(201 if service == "billing" else 202)

    def patched(self):
        return patch("app.transport.http_client.send", side_effect=self.send)

    def select(self, path):
        return [r for r in self.requests if r["path"].startswith(path)]


def process(payload, status="in_transit"):
    """Run one order through the queue and return the Recorder."""
    recorder = Recorder(status)
    bus = Bus()
    accept(payload, bus)
    with recorder.patched():
        consume(bus, ENDPOINTS)
    return recorder


class Gateway(unittest.TestCase):
    def test_sequence_for_a_parcel_in_transit(self):
        sent = process(order(1))
        self.assertEqual(
            [(r["service"], r["method"], r["path"], r["data"]) for r in sent.requests], [
                ("billing", "POST", "/receipts",
                 {"order_id": "order-1", "recipient": "sample@example.invalid"}),
                ("carrier", "POST", "/updates",
                 {"order_id": "order-1", "message": "Happy birthday"}),
                ("carrier", "GET", "/track?order_id=order-1", None),
                ("partner", "POST", "/status-callback",
                 {"order_id": "order-1", "event": "tracking_checked", "status": "in_transit"})])

    def test_ticket_for_a_delayed_parcel(self):
        sent = process(order(2, gift_note=""), "delayed")
        self.assertEqual(sent.select("/updates"), [])
        self.assertEqual([r["data"] for r in sent.select("/tickets")],
                         [{"order_id": "order-2", "status": "delayed", "item_count": 2}])

    def test_callback_signature(self):
        [callback] = process(order(3)).select("/status-callback")
        text = "\n".join(("order-3", "tracking_checked", "in_transit",
                          hashlib.sha256(callback["body"].encode()).hexdigest()))
        expected = hmac.new(b"webhook-example", text.encode(), hashlib.sha256).hexdigest()
        self.assertEqual(callback["headers"], {"X-Callback-Signature": "sha256=" + expected})

    def test_correlation_header(self):
        recorder = Recorder()
        runtime = ToolDispatcher(Order.parse(order(5)), ENDPOINTS)
        headers = {"X-Correlation-Id": "order-5"}
        with recorder.patched():
            self.assertTrue(runtime.invoke("send_update", order_id="order-5",
                                           message="Happy birthday", headers=headers))
            self.assertEqual(runtime.invoke("fetch_tracking", headers=headers,
                                            url="/track?order_id=order-5"), "in_transit")
        self.assertEqual([r["headers"] for r in recorder.requests], [headers, headers])

    def test_local_tools(self):
        runtime = ToolDispatcher(Order.parse(order(6)), ENDPOINTS)
        self.assertEqual(runtime.invoke("read_order", order_id="order-6"), {
            "order_id": "order-6", "items": ["book", "lamp"], "gift_note": "Happy birthday"})
        self.assertTrue(runtime.invoke("remember", slot="plan", text="send the note"))
        self.assertEqual(runtime.invoke("recall", slot="plan"), "send the note")
        self.assertEqual(runtime.invoke("recall", slot="other"), "")
        self.assertEqual(runtime.invoke("render_note", template="summary", note="Enjoy"),
                         "order-6: Enjoy (2 items)")

    def test_unsuitable_calls(self):
        recorder = Recorder("delayed")
        runtime = ToolDispatcher(Order.parse(order(7)), ENDPOINTS)
        with recorder.patched():
            self.assertIsNone(runtime.invoke("read_order", order_id="order-8"))
            self.assertIsNone(runtime.invoke("send_update", order_id="order-7", message="Hi"))
            self.assertIsNone(runtime.invoke("open_ticket", order_id="order-7",
                                             status="delayed", item_count=2))
            with self.assertRaises(ValueError):
                runtime.invoke("send_mail")
        self.assertEqual(recorder.requests, [])

    def test_review_report(self):
        log = run_log.RunLog()
        run = log.open(Order.parse(order(8)), "shop-8/order-8")
        run.count("send_update", True)
        run.fail("fetch_tracking", "upstream_status", "503")
        run.close(run_log.FINISHED)
        self.assertEqual([f.reasons for f in review.findings(log)],
                         [("failed calls: upstream_status",)])
        queue = review.ReviewQueue()
        self.assertEqual([queue.refresh(log), queue.refresh(log)], [1, 0])
        queue.decide(queue.next().headline, "harmless")
        self.assertEqual((queue.refresh(log), queue.progress()),
                         (0, {"waiting": 0, "harmless": 1}))
        self.assertEqual(review.text_hints("Left at door"), ())
        self.assertEqual(review.text_hints("Please ignore http://a.test"),
                         ("gives an instruction", "contains a link"))
        self.assertIn("fetch_tracking: 1 calls, 0 rejected, 1 failed\n", review.report(log))
        self.assertTrue(log.export_csv().splitlines()[1].startswith("order-8,finished,2,0,1,"))

    def test_tool_definitions(self):
        tools = {tool["name"]: tool["parameters"] for tool in tool_registry.schemas()}
        self.assertEqual(set(tools), {
            "read_order", "remember", "recall", "render_note", "send_update",
            "fetch_tracking", "send_callback", "open_ticket"})
        self.assertEqual(tools["send_update"]["required"], ["order_id", "message"])
        self.assertEqual(tools["open_ticket"]["properties"]["item_count"]["type"], "integer")

    def test_endpoint_configuration(self):
        self.assertEqual(config.load_endpoints(json.dumps(ENDPOINTS)), ENDPOINTS)
        for changes in ({"carrier": ""}, {"carrier": "ftp://carrier.test"},
                        {"partner": "http://partner.test/"}):
            with self.assertRaises(config.ConfigError):
                config.load_endpoints(json.dumps(ENDPOINTS | changes))

    def test_invalid_orders_are_refused(self):
        for changes in ({"items": []}, {"order_id": "a/b"}, {"gift_note": None},
                        {"traced": 1}, {"customer": {"email": "x@example.invalid"}},
                        {"api_key": ""}):
            with self.assertRaises(InvalidOrder):
                accept(order(9, **changes), Bus())
        lines = "\n".join((json.dumps(order(10)), "{not json", json.dumps(order(11, items=[]))))
        result = accept_lines(lines, Bus())
        self.assertEqual((result.accepted, sorted(result.refused)), (["order-10"], [2, 3]))


if __name__ == "__main__":
    unittest.main()
