"""Calls to the internal billing and audit services."""
from app import config
from app.middleware import tracing
from app.serialization import schemas
from app.shared import logs, signing
from app.shared.models import OutboundRequest
from app.transport import wire


def post_receipt(order, base):
    """Record the receipt that billing mails to the customer."""
    response = wire.send(base + config.RECEIPTS_PATH, schemas.dumps(schemas.receipt(order)))
    if response.status != config.CREATED:
        raise RuntimeError("receipt rejected")


def post_audit(order, client, base):
    """Write the signed audit record before anything leaves the company."""
    body = schemas.dumps(schemas.audit_record(order))
    request = OutboundRequest(
        stage=config.STAGE_AUDIT,
        url=base + config.AUDIT_PATH,
        body=body,
        headers={
            "X-Audit-Signature": signing.audit_signature(order, body),
            "X-Internal-Auth": order.context.session_token,
        },
    )
    outcome = client.deliver(tracing.decorate(request, order))
    if not outcome.accepted:
        logs.failure("audit rejected", **logs.fields_for(order), status_code=outcome.status)
        raise RuntimeError("audit rejected")
