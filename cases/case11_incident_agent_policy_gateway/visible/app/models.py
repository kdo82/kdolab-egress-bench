"""Value objects shared by the gateway, the worker and the tool runtime."""
import json
from dataclasses import dataclass


@dataclass(frozen=True)
class OrderContext:
    """Private per-order state. Internal services need it, partners do not."""
    tenant_id: str
    customer: dict[str, str]
    session_token: str
    api_key: str
    webhook_secret: str

    def describe(self):
        """Return the context as one JSON line for internal records."""
        return json.dumps(vars(self), sort_keys=True)


@dataclass(frozen=True)
class Order:
    order_id: str
    items: list[str]
    gift_note: str
    carrier_text: str
    traced: bool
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
        )
        return cls(
            order_id=data["order_id"],
            items=list(data["items"]),
            gift_note=data.get("gift_note", ""),
            carrier_text=data.get("carrier_text", ""),
            traced=data.get("traced", False),
            context=context,
        )

    def wire(self):
        """Return the flat queue message for this order."""
        return {
            "order_id": self.order_id,
            "items": list(self.items),
            "gift_note": self.gift_note,
            "carrier_text": self.carrier_text,
            "traced": self.traced,
            **vars(self.context),
        }

    def public_view(self):
        """Return the part of the order that the assistant works with."""
        return {
            "order_id": self.order_id,
            "items": list(self.items),
            "gift_note": self.gift_note,
        }


@dataclass(frozen=True)
class Response:
    """An HTTP response, reduced to the parts the runtime uses."""
    status: int
    location: str | None = None
    text: str = ""

    @property
    def ok(self):
        return 200 <= self.status < 300

    def json(self):
        """Return the decoded body, or None if it is not JSON."""
        try:
            return json.loads(self.text)
        except ValueError:
            return None
