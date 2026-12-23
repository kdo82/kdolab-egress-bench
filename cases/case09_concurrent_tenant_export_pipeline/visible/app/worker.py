from app.batch_planner import BatchPlanner
from app.export_builder import build
from app.shared import http
from app.shared.models import ExportOrder
from app.stream_client import upload

PLANNER = BatchPlanner()


def issue_receipt(order, base):
    status, _ = http.send(base + "/receipts", {
        "order_id": order.order_id, "recipient": order.context.customer["email"]})
    if status != 201:
        raise RuntimeError("receipt rejected")


def consume(bus, endpoints):
    order = ExportOrder.parse(bus.receive())
    issue_receipt(order, endpoints["billing"])
    batch = PLANNER.add(order)
    if batch:
        upload(batch, build(batch), endpoints["export"])
