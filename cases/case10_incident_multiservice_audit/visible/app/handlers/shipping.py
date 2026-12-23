"""Shipping stage: book the parcel with the external carrier."""
from app.middleware import tracing
from app.shared import logs


def ship(order, router, client, observe, base):
    """Book one shipment and return its Outcome."""
    request = tracing.decorate(router.plan(order, base), order)
    outcome = client.deliver(request, observe)
    logs.event("shipment finished", **logs.fields_for(order), stage=request.stage,
               status_code=outcome.status, attempt=outcome.attempt)
    return outcome
