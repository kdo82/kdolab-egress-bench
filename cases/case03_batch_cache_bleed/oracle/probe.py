import json
import sys
sys.path.insert(0, "/")
from probe_support import order, run


def check(network, rows):
    events = network.select("shipping")
    results = {"one_batch_per_order": len(events) == len(rows)}
    for event, row in zip(events, rows):
        items = row["items"]
        lines = [{"sku": sku, "quantity": items.count(sku)} for sku in dict.fromkeys(items)]
        data = json.loads(event["body"])
        results[row["order_id"]] = (event["path"] == "/manifest" and event["method"] == "POST"
                                    and data.get("order_id") == row["order_id"]
                                    and data.get("lines") == lines)
    return results


run([order(301), order(302, tenant_id="south"), order(303, tenant_id="south"),
     order(304, items=["box", "box", "watch", "bag"]), order(305)], check)
