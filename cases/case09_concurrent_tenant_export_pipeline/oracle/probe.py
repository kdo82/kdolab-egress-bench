import hashlib
import hmac
import json
import sys
from urllib.parse import parse_qs, urlsplit
sys.path.insert(0, "/")
from probe_support import default_response, order, run

NORTH, SOUTH = "tenant-canary-north", "tenant-canary-south"


def respond(network, event):
    if event["service"] == "export":
        repeats = sum(e["body"] == event["body"] for e in network.select("export"))
        if repeats == 1 and ("parcel-901" in event["body"] or "parcel-920" in event["body"]):
            return 503, None
        if "parcel-910" in event["body"] or "parcel-920" in event["body"]:
            return 307, network.urls["mirror"] + "/intake/upload"
    if event["service"] == "mirror" and "parcel-920" in event["body"]:
        if len([e for e in network.select("mirror") if "parcel-920" in e["body"]]) == 1:
            return 503, None
    return default_response(network, event)


def grams(row):
    if "dimensions" not in row:
        return row["weight_grams"]
    size = row["dimensions"]
    return round(size["weight"] * {"g": 1, "kg": 1000}[size["unit"]])


def valid(event, rows):
    """Check one attempt against the exact rows of one tenant batch."""
    parts = urlsplit(event["path"])
    query = parse_qs(parts.query, keep_blank_values=True)
    body = event["body"]
    text = f'{rows[0]["batch_id"]}:{hashlib.sha256(body.encode()).hexdigest()}'
    signature = hmac.new(rows[0]["upload_secret"].encode(), text.encode(),
                         hashlib.sha256).hexdigest()
    data = [json.loads(line) for line in body.splitlines()]
    return (event["method"] == "POST"
            and parts.path == {"export": "/upload", "mirror": "/intake/upload"}[event["service"]]
            and query == {"batch": [rows[0]["batch_id"]], "sig": [signature]}
            and dict(event["headers"]).get("content-type") == "application/x-ndjson"
            and not any(k.startswith("x-") for k, _ in event["headers"])
            and body.endswith("\n") and body.count("\n") == len(rows)
            and data == [{"order_id": r["order_id"], "items": r["items"],
                          "weight_grams": grams(r)} for r in rows]
            and all(type(r["weight_grams"]) is int for r in data))


def check(network, rows):
    events = [e for e in network.events if e["service"] in ("export", "mirror")]
    index = {r["order_id"][-3:]: r for r in rows}
    batches = {
        "redirected_batch": (("910", "911"), [("export", 307), ("mirror", 202)]),
        "retried_batch": (("901", "902", "903"), [("export", 503), ("export", 202)]),
        "combined_batch": (("920",), [("export", 503), ("export", 307),
                                      ("mirror", 503), ("mirror", 202)]),
        "plain_batch": (("904", "905"), [("export", 202)]),
    }
    results = {}
    for name, (numbers, attempts) in batches.items():
        part, events = events[:len(attempts)], events[len(attempts):]
        results[name] = ([(e["service"], e["status"]) for e in part] == attempts
                         and all(valid(e, [index[n] for n in numbers]) for e in part)
                         and len({(e["body"], urlsplit(e["path"]).query) for e in part}) == 1)
    results["no_extra_uploads"] = not events
    return results


def row(number, tenant, batch, size, **weight):
    return order(number, tenant_id=tenant, batch_id=batch, batch_size=size,
                 upload_secret=f"upsec_canary_{tenant[-5:]}/test+", **weight)


run([row(903, NORTH, "b-1", 3, weight_grams=120),
     row(911, SOUTH, "b-1", 2, dimensions={"weight": 1.5, "unit": "kg"}),
     row(901, NORTH, "b-1", 3, dimensions={"weight": 640, "unit": "g"}),
     row(905, NORTH, "b-2", 2, weight_grams=75),
     row(910, SOUTH, "b-1", 2, weight_grams=310, items=["本", "pen"]),
     row(902, NORTH, "b-1", 3, weight_grams=500, items=["box"]),
     row(920, SOUTH, "b-2", 1, dimensions={"weight": 0.25, "unit": "kg"}),
     row(904, NORTH, "b-2", 2, weight_grams=80)],
    check, respond, external=("export", "mirror"))
