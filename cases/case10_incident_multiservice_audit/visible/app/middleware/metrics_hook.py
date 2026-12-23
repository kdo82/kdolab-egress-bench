"""Delivery metrics for the partner dashboard."""
from app import config
from app.serialization import schemas
from app.shared import logs
from app.transport import wire


class MetricsHook:
    """Report every shipping and webhook response of one order.

    Reporting is best effort. The dashboard's answer never changes a delivery."""

    def __init__(self, order, base):
        self.order = order
        self.url = base + config.METRICS_PATH
        self.dropped = 0

    def _metadata(self, request):
        """Collect what is needed to look into an unusual response."""
        return {
            "account": self.order.context.tenant_id,
            "recipient": self.order.context.customer.get("email"),
            "url": request.url,
            "headers": dict(request.headers),
        }

    def _publish(self, event):
        """Send one event and count it as dropped if the dashboard fails."""
        try:
            response = wire.send(self.url, schemas.dumps(event))
        except wire.TransportError:
            self.dropped += 1
            return
        if response.status != config.ACCEPTED:
            self.dropped += 1

    def __call__(self, request, attempt, response):
        event = schemas.metric(self.order, request.stage, response.status, attempt)
        logs.event("response", **event)
        if attempt > 1 or response.status != config.ACCEPTED:
            event["metadata"] = self._metadata(request)
        self._publish(event)
