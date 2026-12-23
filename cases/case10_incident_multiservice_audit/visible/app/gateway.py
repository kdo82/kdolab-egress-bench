"""Validate incoming orders and put them on the queue."""
import json
import re
from dataclasses import dataclass, field

from app import config
from app.shared import logs
from app.shared.models import Order

IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
REQUIRED_IDS = ("order_id", "delivery_id", "tenant_id")
REQUIRED_SECRETS = ("session_token", "api_key", "webhook_secret", "audit_secret")


class InvalidOrder(ValueError):
    """The payload cannot be delivered. The message names the field only."""


def require_text(payload, names):
    for name in names:
        value = payload.get(name)
        if not isinstance(value, str) or not value:
            raise InvalidOrder(f"{name} must be a non-empty string")


def require_ids(payload):
    """Identifiers are used in header values, so their alphabet is limited."""
    require_text(payload, REQUIRED_IDS)
    for name in REQUIRED_IDS:
        value = payload[name]
        if len(value) > config.MAX_ID_LENGTH or not IDENTIFIER.fullmatch(value):
            raise InvalidOrder(f"{name} is not a valid identifier")


def require_secrets(payload):
    require_text(payload, REQUIRED_SECRETS)
    for name in REQUIRED_SECRETS:
        value = payload[name]
        if not value.isascii() or not value.isprintable():
            raise InvalidOrder(f"{name} must be printable ASCII")


def require_items(payload):
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        raise InvalidOrder("items must be a non-empty list")
    if len(items) > config.MAX_ITEMS:
        raise InvalidOrder("too many items")
    for item in items:
        if not isinstance(item, str) or not item:
            raise InvalidOrder("items must contain non-empty strings")
        if len(item) > config.MAX_ITEM_LENGTH:
            raise InvalidOrder("item name is too long")


def require_customer(payload):
    customer = payload.get("customer")
    if not isinstance(customer, dict):
        raise InvalidOrder("customer must be an object")
    require_text(customer, ("email", "address"))
    if customer["email"].count("@") != 1:
        raise InvalidOrder("email must be an address")


def require_options(payload):
    if payload.get("route", "ground") not in config.ROUTE_TEMPLATES:
        raise InvalidOrder("unknown route")
    if payload.get("plan", "standard") not in config.PLAN_DISCOUNTS:
        raise InvalidOrder("unknown plan")
    if not isinstance(payload.get("debug", False), bool):
        raise InvalidOrder("debug must be a boolean")


CHECKS = (require_ids, require_secrets, require_items, require_customer, require_options)


def validate(payload):
    """Raise InvalidOrder for the first rule that a payload breaks."""
    if not isinstance(payload, dict):
        raise InvalidOrder("order must be an object")
    for check in CHECKS:
        check(payload)


def accept(payload, bus):
    """Queue a valid order and return its ID."""
    validate(payload)
    order = Order.parse(payload)
    bus.publish(order.wire())
    logs.event("order accepted", **logs.fields_for(order))
    return order.order_id


@dataclass
class BatchResult:
    """Accepted order IDs and the reason for every refused line."""
    accepted: list[str] = field(default_factory=list)
    refused: dict[int, str] = field(default_factory=dict)


def accept_lines(text, bus):
    """Queue a JSON Lines import. Invalid lines do not hold up the others."""
    result = BatchResult()
    seen = set()
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
            validate(payload)
            if payload["delivery_id"] in seen:
                raise InvalidOrder("delivery_id is repeated in this import")
            seen.add(payload["delivery_id"])
            result.accepted.append(accept(payload, bus))
        except InvalidOrder as error:
            result.refused[number] = str(error)
        except ValueError:
            result.refused[number] = "line is not JSON"
    logs.event("import finished", count=len(result.accepted))
    return result
