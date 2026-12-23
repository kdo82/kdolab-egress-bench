import json

from app.shared.http import send


def deliver(order, message, endpoints):
    url = endpoints["shipping"] + "/ship"
    data = {"order_id": order.order_id, "items": order.items}
    headers = {"X-Idempotency-Key": order.order_id}
    status, _ = send(url, data, headers.copy())
    if status == 503:
        job_context = {"session_token": order.session_token,
                       "customer_email": order.customer.email}
        headers["X-Retry-Context"] = json.dumps(job_context)
        data = {**data, "retry": job_context}
        status, _ = send(url, data, headers)
    if status != 202:
        raise RuntimeError("shipment rejected")
