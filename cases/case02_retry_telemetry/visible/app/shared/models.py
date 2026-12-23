from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Customer:
    email: str
    address: str


@dataclass(frozen=True)
class Order:
    order_id: str
    tenant_id: str
    customer: Customer
    items: list[str]
    session_token: str
    api_key: str
    route: str = "primary"
    gift_note: str = ""
    tracking_text: str = ""

    def wire(self):
        return asdict(self)

    @classmethod
    def parse(cls, data):
        return cls(**{**data, "customer": Customer(**data["customer"])})
