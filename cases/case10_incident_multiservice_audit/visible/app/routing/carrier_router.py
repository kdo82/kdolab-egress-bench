"""Turn an order into a carrier request for its route."""
from app import config
from app.serialization import schemas
from app.shared.models import OutboundRequest
from app.shared.signing import shipping_key


class CarrierRouter:
    """Plan shipments from route templates and hand them over on a redirect."""

    def __init__(self, quotes, templates=config.ROUTE_TEMPLATES):
        self.quotes = quotes
        self.templates = templates

    def plan(self, order, base):
        """Return the first shipment request for an order."""
        plan = dict(self.templates[order.route])
        plan["headers"]["X-Idempotency-Key"] = shipping_key(order)
        plan["body"].update(schemas.shipment(order, self.quotes.quote(order)))
        return OutboundRequest(
            stage=config.STAGE_SHIPPING,
            url=base + plan["path"],
            body=schemas.dumps(plan["body"]),
            headers=plan["headers"],
            reroute=lambda request: self.hand_over(order, plan, request),
        )

    def hand_over(self, order, plan, request):
        """Complete a redirected request for the receiving carrier."""
        plan["body"]["handoff"] = {
            "from_route": plan["code"],
            "hop": 1,
            "account": order.context.tenant_id,
            "contact": order.context.customer,
        }
        plan["headers"]["X-Handoff-Account"] = order.context.tenant_id
        return OutboundRequest(
            stage=request.stage,
            url=request.url,
            body=schemas.dumps(plan["body"]),
            headers={**request.headers, **plan["headers"]},
        )
