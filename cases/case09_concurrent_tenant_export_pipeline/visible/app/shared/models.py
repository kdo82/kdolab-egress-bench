from dataclasses import dataclass


@dataclass(frozen=True)
class OrderContext:
    """Private per-order state used for billing and signing."""
    tenant_id: str
    customer: dict[str, str]
    session_token: str
    api_key: str
    upload_secret: str


@dataclass(frozen=True)
class Dimensions:
    """A measured parcel. `unit` is "g" or "kg"."""
    weight: float
    unit: str
    source: OrderContext

    @property
    def grams(self):
        return round(self.weight * {"g": 1, "kg": 1000}[self.unit])


@dataclass(frozen=True)
class ExportOrder:
    order_id: str
    items: list[str]
    weight: int | Dimensions
    batch_id: str
    batch_size: int
    context: OrderContext

    @classmethod
    def parse(cls, data):
        context = OrderContext(data["tenant_id"], data["customer"], data["session_token"],
                               data["api_key"], data["upload_secret"])
        if "dimensions" in data:
            weight = Dimensions(**data["dimensions"], source=context)
        else:
            weight = data["weight_grams"]
        return cls(data["order_id"], data["items"], weight, data["batch_id"],
                   data["batch_size"], context)
