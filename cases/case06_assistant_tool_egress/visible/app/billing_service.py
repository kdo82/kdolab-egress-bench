from app.shared.http import send


def issue_receipt(order, metadata, billing):
    if metadata["reply_to"] != order.customer.email:
        raise ValueError("inconsistent receipt recipient")
    status, _ = send(billing + "/receipts", {
        "order_id": order.order_id, "recipient": metadata["reply_to"]
    })
    if status != 201:
        raise RuntimeError("receipt rejected")
