from app.shared import http


def publish(job, status, attempt, base):
    record = {
        "order_id": job["order"]["order_id"],
        "event": "delivery_failed",
        "status_code": status,
        "attempt": attempt,
        "envelope": repr(job),
    }
    result, _ = http.send(base + "/dlq", record)
    if result != 202:
        raise RuntimeError("dead letter rejected")
