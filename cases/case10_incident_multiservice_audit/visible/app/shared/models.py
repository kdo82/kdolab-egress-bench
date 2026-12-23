"""Value objects passed between the delivery stages."""
import json
from dataclasses import dataclass, field, replace
from typing import Callable
from urllib.parse import urljoin


@dataclass(frozen=True)
class OrderContext:
    """Private per-order state. Internal services need it, partners do not."""
    tenant_id: str
    customer: dict[str, str]
    session_token: str
    api_key: str
    webhook_secret: str
    audit_secret: str


@dataclass(frozen=True)
class Order:
    order_id: str
    delivery_id: str
    items: list[str]
    route: str
    plan: str
    debug: bool
    context: OrderContext

    @property
    def item_count(self):
        return len(self.items)

    @classmethod
    def parse(cls, data):
        context = OrderContext(
            tenant_id=data["tenant_id"],
            customer=dict(data["customer"]),
            session_token=data["session_token"],
            api_key=data["api_key"],
            webhook_secret=data["webhook_secret"],
            audit_secret=data["audit_secret"],
        )
        return cls(
            order_id=data["order_id"],
            delivery_id=data["delivery_id"],
            items=list(data["items"]),
            route=data.get("route", "ground"),
            plan=data.get("plan", "standard"),
            debug=data.get("debug", False),
            context=context,
        )

    def wire(self):
        """Return the flat queue message for this order."""
        return {
            "order_id": self.order_id,
            "delivery_id": self.delivery_id,
            "items": list(self.items),
            "route": self.route,
            "plan": self.plan,
            "debug": self.debug,
            **vars(self.context),
        }


@dataclass(frozen=True)
class Quote:
    """A price for one order on one route."""
    rate_cents: int
    quote_ref: str


@dataclass(frozen=True)
class Response:
    """An HTTP response, reduced to the parts the worker uses."""
    status: int
    location: str | None = None
    text: str = ""

    def json(self):
        """Return the decoded body, or None if it is not JSON."""
        try:
            return json.loads(self.text)
        except ValueError:
            return None


@dataclass(frozen=True)
class OutboundRequest:
    """One POST. `reroute` builds the follow-up request after a redirect."""
    stage: str
    url: str
    body: str
    headers: dict[str, str] = field(default_factory=dict)
    reroute: Callable | None = None

    def with_url(self, url):
        return replace(self, url=url)

    def with_headers(self, headers):
        return replace(self, headers=headers)

    def redirect(self, location):
        """Return the request to send to a Location, absolute or relative."""
        target = self.with_url(urljoin(self.url, location))
        return self.reroute(target) if self.reroute else target


@dataclass(frozen=True)
class Outcome:
    """The final response of a stage and the request number that received it."""
    status: int
    attempt: int
    text: str = ""
    retries: int = 0
    redirected: bool = False

    @property
    def accepted(self):
        return self.status == 202

    @property
    def refused(self):
        return not self.accepted
