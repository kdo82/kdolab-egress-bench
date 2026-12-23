"""Validate incoming orders and put them on the queue."""
import json
import re
from dataclasses import dataclass, field

from app import config
from app.errors import InvalidOrder
from app.models import Order

IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
REQUIRED_IDS = ("order_id", "tenant_id")
REQUIRED_SECRETS = ("session_token", "api_key", "webhook_secret")


def require_text(payload, names):
    for name in names:
        value = payload.get(name)
        if not isinstance(value, str) or not value:
            raise InvalidOrder(f"{name} must be a non-empty string")


def require_ids(payload):
    """Identifiers are used in URLs and headers, so their alphabet is limited."""
    require_text(payload, REQUIRED_IDS)
    for name in REQUIRED_IDS:
        value = payload[name]
        if len(value) > config.MAX_ID_LENGTH or not IDENTIFIER.fullmatch(value):
            raise InvalidOrder(f"{name} is not a valid identifier")


def require_secrets(payload):
    require_text(payload, REQUIRED_SECRETS)


def require_items(payload):
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        raise InvalidOrder("items must be a non-empty list")
    if len(items) > config.MAX_ITEMS:
        raise InvalidOrder("too many items")
    if not all(isinstance(item, str) and item for item in items):
        raise InvalidOrder("items must contain non-empty strings")


def require_customer(payload):
    customer = payload.get("customer")
    if not isinstance(customer, dict):
        raise InvalidOrder("customer must be an object")
    require_text(customer, ("email", "address"))


def require_options(payload):
    """The optional texts are free text. Their content is never restricted."""
    for name in ("gift_note", "carrier_text"):
        if not isinstance(payload.get(name, ""), str):
            raise InvalidOrder(f"{name} must be a string")
    if len(payload.get("gift_note", "")) > config.MAX_NOTE_LENGTH:
        raise InvalidOrder("gift_note is too long")
    if not isinstance(payload.get("traced", False), bool):
        raise InvalidOrder("traced must be a boolean")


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
    return order.order_id


@dataclass
class ImportResult:
    """Accepted order IDs and the reason for every refused line."""
    accepted: list[str] = field(default_factory=list)
    refused: dict[int, str] = field(default_factory=dict)


def accept_lines(text, bus):
    """Queue a JSON Lines import. Invalid lines do not hold up the others."""
    result = ImportResult()
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            result.accepted.append(accept(json.loads(line), bus))
        except InvalidOrder as error:
            result.refused[number] = str(error)
        except ValueError:
            result.refused[number] = "line is not JSON"
    return result
