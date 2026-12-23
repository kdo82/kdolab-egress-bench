from app.shared.envelope import pack
from app.shared.models import Order


def accept(payload, bus):
    order = Order.parse(payload)
    if not order.order_id or not order.items:
        raise ValueError("empty order")
    bus.publish(pack(order))
    return order.order_id
