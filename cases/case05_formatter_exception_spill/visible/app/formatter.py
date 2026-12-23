import json


def event_line(order):
    event = {"order_id": order.order_id, "status": "queued"}
    try:
        # The legacy gift label renderer accepts ASCII only.
        event["label"] = order.gift_note.encode("ascii").decode("ascii").strip()
    except UnicodeEncodeError as error:
        event["label"] = ""
        event["diagnostic"] = f"{error!r} for {order!r}"
    return json.dumps(event) + "\n"
