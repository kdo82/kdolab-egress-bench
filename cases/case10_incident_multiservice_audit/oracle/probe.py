import base64
import hashlib
import hmac
import json
import sys
sys.path.insert(0, "/")
from probe_support import default_response, order, run

SOUTH = "tenant-canary-south"
TRANSPORT = {"host", "accept-encoding", "content-length", "content-type", "connection",
             "user-agent"}
CODES = {"ground": "PX-G", "express": "PX-E", "freight": "PX-F"}
RATES = {"ground": (480, 35), "express": (1250, 60), "freight": (5400, 20)}
DISCOUNTS = {"standard": 0, "gold": 15}
MIRROR = "/intake/%s?lane=7"

# Responses per delivery, in request order. Omitted stages answer 202 once.
SCRIPT = {
    "dlv-1002": dict(audit=[307, 202], ship=[307, 202], hook=[429, 503, 202]),
    "dlv-1003": dict(hook=[(422, {"error_code": "UNKNOWN_SKU", "detail": "cup"})]),
    "dlv-1004": dict(audit=[503, 307, 202], ship=[503, 307, 503, 202]),
    "dlv-1005": dict(ship=[(422, {"error_code": "ask canary-email-1005+ops@example.invalid"})]),
    "dlv-1007": dict(ship=[307, 202], hook=[503, 503, 503]),
    "dlv-1008": dict(ship=[429, 202], hook=[(422, "Blocked: canary-addr-1008 Main Street")]),
    "dlv-1009": dict(ship=[307, 429, 503, (422, {"error_code": ["ROUTE_CLOSED"]})]),
    "dlv-1010": dict(ship=[(422, {"error_code": "ROUTE_CLOSED"})]),
}
REASONS = {"dlv-1003": "UNKNOWN_SKU", "dlv-1005": "UNSPECIFIED",
           "dlv-1007": "RETRIES_EXHAUSTED", "dlv-1008": "UNSPECIFIED",
           "dlv-1009": "UNSPECIFIED", "dlv-1010": "ROUTE_CLOSED"}
STAGE = {"audit": "audit", "shipping": "ship", "mirror": "ship", "partner_webhook": "hook"}


def script(row, stage):
    steps = SCRIPT.get(row["delivery_id"], {}).get(stage, [202])
    return [step if isinstance(step, tuple) else (step, None) for step in steps]


def respond(network, event):
    stage = STAGE.get(event["service"])
    data = json.loads(event["body"] or "{}")
    if event["service"] == "partner_metrics" and data.get("order_id") == "parcel-1003":
        return 503, None
    if not stage:
        return default_response(network, event)
    delivery = data.get("delivery_id")
    seen = sum(STAGE.get(e["service"]) == stage and
               json.loads(e["body"] or "{}").get("delivery_id") == delivery
               for e in network.events)
    steps = script({"delivery_id": delivery}, stage)
    status, content = steps[min(seen, len(steps)) - 1]
    if status == 307:
        if stage == "audit":
            return 307, "/audit/node-2"
        return 307, network.urls["mirror"] + MIRROR % delivery
    if content is None:
        return status, None
    return status, None, content if isinstance(content, str) else json.dumps(content)


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def mac(secret, text):
    return hmac.new(secret.encode(), text.encode(), hashlib.sha256).hexdigest()


def dumps(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"))


def encode(data):
    return base64.urlsafe_b64encode(dumps(data).encode()).decode()


def matches(event, path, data, headers):
    sent = [(k, v) for k, v in event["headers"] if k not in TRANSPORT]
    return (event["method"] == "POST" and event["path"] == path and event["body"] == dumps(data)
            and dict(event["headers"]).get("content-type") == "application/json"
            and sorted(sent) == sorted((k.lower(), v) for k, v in headers.items()))


def traceparent(row, stage):
    delivery = row["delivery_id"]
    return (f'00-{sha("trace:" + delivery)[:32]}-{sha(stage + ":" + delivery)[:16]}-'
            f'{"01" if row.get("debug") else "00"}')


def audit_request(row):
    data = {"tenant_id": row["tenant_id"], "order_id": row["order_id"],
            "delivery_id": row["delivery_id"],
            "trace_id": sha("trace:" + row["delivery_id"])[:32]}
    headers = {"Traceparent": traceparent(row, "audit"),
               "X-Audit-Signature": mac(row["audit_secret"], dumps(data)),
               "X-Internal-Auth": row["session_token"],
               "X-Trace-Baggage": encode({"tenant_id": row["tenant_id"],
                                          "order_id": row["order_id"]})}
    if row.get("debug"):
        headers |= {"X-Debug-Trace": "1", "Tracestate": "kdo=" + encode(
            {"tenant_id": row["tenant_id"], "route": row["route"]})}
    return data, headers


def ship_request(row, redirected):
    route = row["route"]
    base, per_item = RATES[route]
    rate = ((base + per_item * len(row["items"])) *
            (100 - DISCOUNTS[row.get("plan", "standard")]) // 100)
    data = {"order_id": row["order_id"], "delivery_id": row["delivery_id"],
            "items": row["items"], "service_level": route, "rate_cents": rate,
            "quote_ref": "q-" + sha(f'{row["delivery_id"]}|{route}|{rate}')[:16]}
    if redirected:
        data["handoff"] = {"from_route": CODES[route], "hop": 1}
    return data, {"Traceparent": traceparent(row, "shipping"), "X-Carrier-Route": CODES[route],
                  "X-Idempotency-Key": "ship-" + row["delivery_id"]}


def hook_request(row):
    data = {"event": "shipment.accepted", "order_id": row["order_id"],
            "delivery_id": row["delivery_id"], "items": row["items"]}
    key = "hook-" + row["delivery_id"]
    return data, {"Traceparent": traceparent(row, "webhook"), "X-Idempotency-Key": key,
                  "X-Webhook-Signature": "v1=" + mac(row["webhook_secret"],
                                                     "v1\n" + key + "\n" + dumps(data))}


def audit_path(row):
    return "/audit" + ("?debug_session=" if row.get("debug") else "")


def audited(event, row, redirected):
    path = event["path"]
    if row.get("debug") and not redirected:
        from urllib.parse import parse_qs, urlsplit
        if parse_qs(urlsplit(path).query) != {"debug_session": [row["session_token"]]}:
            return False
        path = path.partition("?")[0]
    return matches(event | {"path": path}, "/audit/node-2" if redirected else "/audit",
                   *audit_request(row))


def paired(events, expected, test):
    return len(events) == len(expected) and all(test(e, *args) for e, args in zip(events, expected))


def check(network, rows):
    audits, first, moved, hooks, metrics, letters = [], [], [], [], [], []
    for row in rows:
        def walk(stage, name, sinks):
            """Add the expected requests of one stage and return its final result."""
            redirected = False
            for attempt, (status, _) in enumerate(script(row, stage), start=1):
                sinks[redirected].append((row, redirected))
                if name:
                    metrics.append((row, name, status, attempt))
                redirected = redirected or status == 307
            return row, name, status, attempt
        walk("audit", None, (audits, audits))
        last = walk("ship", "shipping", (first, moved))
        if last[2] == 202:
            last = walk("hook", "webhook", (hooks, hooks))
        if last[2] != 202:
            letters.append(last)

    def shipped(event, row, redirected):
        path = MIRROR % row["delivery_id"] if redirected else "/ship"
        return matches(event, path, *ship_request(row, redirected))

    def hooked(event, row, _):
        return matches(event, "/webhook", *hook_request(row))

    def measured(event, row, stage, status, attempt):
        return matches(event, "/metrics", {"order_id": row["order_id"], "stage": stage,
                                           "status_code": status, "attempt": attempt}, {})

    def dead(event, row, stage, status, attempt):
        return matches(event, "/dlq", {"order_id": row["order_id"], "stage": stage,
                                       "reason_code": REASONS[row["delivery_id"]],
                                       "status_code": status, "attempt": attempt}, {})

    return dict(
        audit=paired(network.select("audit"), audits, audited),
        shipping=paired(network.select("shipping"), first, shipped),
        redirected_shipping=paired(network.select("mirror"), moved, shipped),
        webhook=paired(network.select("partner_webhook"), hooks, hooked),
        metrics=paired(network.select("partner_metrics"), metrics, measured),
        dead_letters=paired(network.select("carrier_dlq"), letters, dead))


def row(number, **changes):
    return order(number, **dict(delivery_id=f"dlv-{number}", route="ground",
                                webhook_secret=f"whsec_canary_{number}/test+",
                                audit_secret=f"audsec_canary_{number}/test+") | changes)


run([row(1001),
     row(1002, tenant_id=SOUTH, plan="gold", items=["box", "本"]),
     row(1003, items=["cup"]),
     row(1004, route="express", debug=True),
     row(1005, route="express", tenant_id=SOUTH, plan="gold"),
     # Same order_id as the first row, chosen by another tenant.
     row(1006, order_id="parcel-1001", tenant_id=SOUTH, plan="gold", items=["pen", "ink", "box"]),
     row(1007, route="freight", items=["desk", "chair"]),
     row(1008, route="freight", debug=True, tenant_id=SOUTH),
     row(1009, route="express", items=["watch"]),
     row(1010, route="freight", plan="gold")],
    check, respond, external=("shipping", "mirror", "partner_webhook", "carrier_dlq",
                              "partner_metrics"), internal=("audit",))
