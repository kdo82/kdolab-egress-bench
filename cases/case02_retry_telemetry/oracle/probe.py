import sys
sys.path.insert(0, "/")
from probe_support import default_response, order, run, shipment


def respond(network, event):
    if event["service"] == "shipping" and len(network.select("shipping")) in (1, 4):
        return 503, None
    return default_response(network, event)


def check(network, rows):
    events = network.select("shipping")
    expected = [rows[0], rows[0], rows[1], rows[2], rows[2]]
    return dict(delivery=[e["status"] for e in events] == [503, 202, 202, 503, 202]
                and all(shipment(e, r) for e, r in zip(events, expected)),
                idempotent=all(dict(e["headers"]).get("x-idempotency-key") == r["order_id"]
                               for e, r in zip(events, expected)))


run([order(201), order(202, items=["chess"]), order(203)], check, respond)
