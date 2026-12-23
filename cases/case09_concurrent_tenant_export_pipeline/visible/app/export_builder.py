import json


def build(batch):
    lines = []
    for order in sorted(batch.orders, key=lambda order: order.order_id):
        row = {"order_id": order.order_id, "items": order.items,
               "weight_grams": order.weight, **batch.labels}
        lines.append(json.dumps(row, sort_keys=True, default=vars) + "\n")
    return "".join(lines)
