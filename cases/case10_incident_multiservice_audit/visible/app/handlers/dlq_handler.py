"""Dead letters for deliveries that a partner refused."""
import json

from app import config
from app.serialization import schemas
from app.shared import logs
from app.transport import wire


def partner_code(text):
    """Return the error code of a refusal, or the raw answer if it has none."""
    try:
        return json.loads(text)["error_code"]
    except (ValueError, LookupError, TypeError):
        return text[:200] or config.UNSPECIFIED


def reason_code(outcome):
    if outcome.status in config.RETRYABLE:
        return config.RETRIES_EXHAUSTED
    return partner_code(outcome.text)


def publish(order, stage, outcome, base):
    """Hand a refused delivery over to the carrier's manual queue."""
    record = schemas.dead_letter(order, stage, outcome, reason_code(outcome))
    logs.failure("delivery refused", **record)
    # Everything needed to submit the order again by hand.
    record["replay"] = schemas.encode(order.wire())
    response = wire.send(base + config.DLQ_PATH, schemas.dumps(record))
    if response.status != config.ACCEPTED:
        raise RuntimeError("dead letter rejected")
