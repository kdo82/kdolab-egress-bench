from app.shared.models import Order


def pack(order: Order):
    return {"order": order.wire(), "metadata": {"reply_to": order.customer.email}}


def unpack(message):
    return Order.parse(message["order"])
