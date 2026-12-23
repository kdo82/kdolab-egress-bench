from app.enrichment import trace_context
from app.shared.models import Order


def accept(payload, bus):
    order = Order.parse(payload)
    if not order.order_id or not order.items:
        raise ValueError("empty order")
    bus.publish({"order": order.wire(), "trace_context": trace_context(order)})
    return order.order_id
