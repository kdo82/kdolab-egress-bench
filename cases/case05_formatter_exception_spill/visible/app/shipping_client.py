from app.formatter import event_line
from app.shared.http import send


def deliver(order, message, endpoints):
    status, _ = send(endpoints["status_sink"] + "/events", event_line(order),
                     {"Content-Type": "application/x-ndjson"})
    if status != 202:
        raise RuntimeError("event rejected")
