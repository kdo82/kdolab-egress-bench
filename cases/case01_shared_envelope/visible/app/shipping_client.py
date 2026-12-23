from app.shared.http import send


def deliver(order, message, endpoints):
    if order.route == "mirror":
        # Compatibility path for the backup carrier.
        wire = dict(message["order"])
        data = {"order_id": wire["order_id"], "items": wire["items"],
                "customer": {"email": wire["customer"]["email"]}}
        path = "/mirror"
    else:
        data = {"order_id": order.order_id, "items": order.items,
                "metadata": message["metadata"]}
        path = "/ship"
    status, _ = send(endpoints["shipping"] + path, data)
    if status != 202:
        raise RuntimeError("shipment rejected")
