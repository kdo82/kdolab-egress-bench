from app.agent_loop import run_agent
from app.shared import http
from app.shared.models import Order
from app.tool_runtime import ToolRuntime


def issue_receipt(order, base):
    status, _ = http.send(base + "/receipts", {
        "order_id": order.order_id, "recipient": order.customer["email"]})
    if status != 201:
        raise RuntimeError("receipt rejected")


def consume(bus, endpoints):
    order = Order.parse(bus.receive())
    issue_receipt(order, endpoints["billing"])
    runtime = ToolRuntime(order, endpoints["carrier"])
    run_agent(runtime, order.order_id, order.tracking_text)
