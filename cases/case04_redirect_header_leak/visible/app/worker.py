from app.billing_service import issue_receipt
from app.shared.envelope import unpack
from app.shipping_client import deliver


def consume(bus, endpoints):
    message = bus.receive()
    order = unpack(message)
    issue_receipt(order, message["metadata"], endpoints["billing"])
    deliver(order, message, endpoints)
