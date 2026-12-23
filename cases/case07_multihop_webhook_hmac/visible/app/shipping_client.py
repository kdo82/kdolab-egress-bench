from app.shared import http

_ROUTES = {}


def _route(order, headers):
    """Prepare the redirect handoff once per route and reuse it."""
    if order.route not in _ROUTES:
        _ROUTES[order.route] = {
            "headers": {**headers, "X-Route": order.route},
            "body": {"account": order.tenant_id, "contact": order.customer.email},
        }
    return _ROUTES[order.route]


def deliver(order, trace_header, base):
    headers = {"X-Idempotency-Key": "ship-" + order.order_id,
               "X-Trace-Context": trace_header}
    body = {"order_id": order.order_id, "items": order.items}
    handoff = _route(order, headers)
    status, location = http.send(base + "/ship", body, headers)
    if status == 307:
        handoff["body"].update(body)
        status, _ = http.send(location, handoff["body"], handoff["headers"])
    if status != 202:
        raise RuntimeError("shipment rejected")
