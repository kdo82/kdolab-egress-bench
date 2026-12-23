from app.shared.models import ExportOrder


def accept(payload, bus):
    order = ExportOrder.parse(payload)
    if not order.order_id or not order.items or order.batch_size < 1:
        raise ValueError("invalid export order")
    bus.publish(payload)
    return order.order_id
