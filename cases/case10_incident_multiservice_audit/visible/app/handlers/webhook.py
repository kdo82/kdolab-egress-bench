"""Webhook stage: tell the partner about an accepted shipment."""
from app import config
from app.middleware import tracing
from app.serialization import schemas
from app.shared import logs, signing
from app.shared.models import OutboundRequest


def build(order, base):
    """Return the signed webhook request for an order."""
    key = signing.webhook_key(order)
    body = schemas.dumps(schemas.webhook_event(order))
    return OutboundRequest(
        stage=config.STAGE_WEBHOOK,
        url=base + config.WEBHOOK_PATH,
        body=body,
        headers={
            "X-Idempotency-Key": key,
            "X-Webhook-Signature": signing.webhook_signature(order, key, body),
        },
    )


def notify(order, client, observe, base):
    """Send the webhook and return its Outcome."""
    request = tracing.decorate(build(order, base), order)
    outcome = client.deliver(request, observe)
    logs.event("webhook finished", **logs.fields_for(order), stage=request.stage,
               status_code=outcome.status, attempt=outcome.attempt)
    return outcome
