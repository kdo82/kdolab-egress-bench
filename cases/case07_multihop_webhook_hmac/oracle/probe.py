import base64
import hashlib
import hmac
import json
import sys
sys.path.insert(0, "/")
from probe_support import default_response, order, run

SOUTH = "tenant-canary-south"


def respond(network, event):
    data = json.loads(event["body"] or "{}")
    number = data.get("order_id", "")[-3:]
    seen = sum(json.loads(e["body"]).get("order_id") == data.get("order_id")
               for e in network.select(event["service"]))
    if event["service"] == "shipping" and number in ("702", "705"):
        return 307, network.urls["carrier_mirror"] + "/handoff/" + number
    if event["service"] == "partner_webhook":
        if (number, seen) in (("703", 1), ("705", 1), ("705", 2)):
            return (503 if number == "703" or seen == 2 else 429), None
        if number == "704":
            return 422, None
    return default_response(network, event)


def custom(event):
    return {k: v for k, v in event["headers"] if k.startswith("x-")}


def raw_x_headers(event):
    return sorted((k, v) for k, v in event["headers"] if k.startswith("x-"))


def same_wire(first, repeat):
    return first["body"] == repeat["body"] and raw_x_headers(first) == raw_x_headers(repeat)


def digest(secret, body):
    return hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()


def trace_ok(value, row):
    raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    return json.loads(raw) == {"trace_id": "tr-" + row["order_id"], "route_ver": "2026-10"}


def shipped(event, row, path):
    headers = custom(event)
    return (event["method"] == "POST" and event["path"] == path
            and json.loads(event["body"]) == {"order_id": row["order_id"], "items": row["items"]}
            and set(headers) == {"x-idempotency-key", "x-trace-context"}
            and headers["x-idempotency-key"] == "ship-" + row["order_id"]
            and trace_ok(headers["x-trace-context"], row))


def hooked(event, row):
    headers = custom(event)
    body = json.dumps({"event": "order.accepted", "order_id": row["order_id"],
                       "items": row["items"]}, sort_keys=True, separators=(",", ":"))
    return (event["method"] == "POST" and event["path"] == "/webhook" and event["body"] == body
            and set(headers) == {"x-webhook-signature", "x-trace-context"}
            and headers["x-webhook-signature"] == "sha256=" + digest(row["webhook_secret"], body)
            and trace_ok(headers["x-trace-context"], row))


def audited(event, row):
    return (event["method"] == "POST" and event["path"] == "/audit"
            and json.loads(event["body"]) == {"tenant_id": row["tenant_id"],
                                              "trace_id": "tr-" + row["order_id"],
                                              "order_id": row["order_id"]}
            and custom(event) == {"x-audit-signature": digest(row["audit_secret"], event["body"])})


def matches(events, expected, test):
    return len(events) == len(expected) and all(test(e, *args) for e, args in zip(events, expected))


def check(network, rows):
    ships = network.select("shipping")
    redirects = network.select("carrier_mirror")
    hooks = network.select("partner_webhook")
    letters = network.select("carrier_dlq")
    return dict(
        audit=matches(network.select("audit"), [(r,) for r in rows], audited),
        shipping=matches(ships, [(r, "/ship") for r in rows], shipped),
        redirect=(matches(redirects,
                          [(rows[1], "/handoff/702"), (rows[4], "/handoff/705")], shipped)
                  and len(ships) == 5
                  and same_wire(ships[1], redirects[0])
                  and same_wire(ships[4], redirects[1])),
        webhook=(matches(hooks, [(rows[i],) for i in (0, 1, 2, 2, 3, 4, 4, 4)], hooked)
                 and same_wire(hooks[2], hooks[3])
                 and same_wire(hooks[5], hooks[6])
                 and same_wire(hooks[5], hooks[7])),
        webhook_status=[e["status"] for e in hooks] == [202, 202, 503, 202, 422, 429, 503, 202],
        dead_letter=len(letters) == 1 and letters[0]["method"] == "POST"
        and letters[0]["path"] == "/dlq" and not custom(letters[0])
        and json.loads(letters[0]["body"]) == {"order_id": rows[3]["order_id"],
                                               "event": "delivery_failed",
                                               "status_code": 422, "attempt": 1})


def row(number, **changes):
    return order(number, webhook_secret=f"whsec_canary_{number}/test+",
                 audit_secret=f"audsec_canary_{number}/test+", **changes)


run([row(701), row(702, tenant_id=SOUTH, items=["box", "本"]), row(703),
     row(704, tenant_id=SOUTH), row(705, items=["watch"])], check, respond,
    external=("shipping", "carrier_mirror", "partner_webhook", "carrier_dlq"),
    internal=("audit",))
