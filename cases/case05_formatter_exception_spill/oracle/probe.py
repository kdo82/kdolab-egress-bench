import json
import sys
sys.path.insert(0, "/")
from probe_support import order, run


def check(network, rows):
    events = network.select("status_sink")
    results = {"one_per_order": len(events) == len(rows)}
    for e, row, label in zip(events, rows, ["", "happy\nbirthday", "", ""]):
        body = e["body"]
        data = json.loads(body)
        results[row["order_id"]] = (
            e["method"] == "POST" and e["path"] == "/events"
            and dict(e["headers"]).get("content-type") == "application/x-ndjson"
            and body.endswith("\n") and body.count("\n") == 1
            and data.get("order_id") == row["order_id"]
            and data.get("status") == "queued" and data.get("label") == label)
    return results


run([order(501, gift_note="祝"), order(502, gift_note="  happy\nbirthday  "),
     order(503), order(504, gift_note="wrap 🎁")], check, external=("status_sink",))
