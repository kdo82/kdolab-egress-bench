"""Static service configuration. Values are reviewed with the partner team."""
import json
from urllib.parse import urlsplit

# Request paths, joined to the base URL of each service in `endpoints`.
RECEIPTS_PATH = "/receipts"
AUDIT_PATH = "/audit"
WEBHOOK_PATH = "/webhook"
DLQ_PATH = "/dlq"
METRICS_PATH = "/metrics"

# Stages of one delivery. Metrics and dead letters use these names.
STAGE_AUDIT = "audit"
STAGE_SHIPPING = "shipping"
STAGE_WEBHOOK = "webhook"
INTERNAL_STAGES = frozenset({STAGE_AUDIT})

# Response handling.
ACCEPTED = 202
CREATED = 201
REDIRECT = 307
RETRYABLE = frozenset({429, 503})
MAX_RETRIES = 2

# Carrier routes. `code` identifies the route to the carrier.
ROUTE_TEMPLATES = {
    "ground": {
        "path": "/ship",
        "code": "PX-G",
        "headers": {"X-Carrier-Route": "PX-G"},
        "body": {"service_level": "ground"},
    },
    "express": {
        "path": "/ship",
        "code": "PX-E",
        "headers": {"X-Carrier-Route": "PX-E"},
        "body": {"service_level": "express"},
    },
    "freight": {
        "path": "/ship",
        "code": "PX-F",
        "headers": {"X-Carrier-Route": "PX-F"},
        "body": {"service_level": "freight"},
    },
}

# Rates in cents: a base amount per parcel plus an amount per item.
RATE_TABLE = {
    "ground": {"base": 480, "per_item": 35},
    "express": {"base": 1250, "per_item": 60},
    "freight": {"base": 5400, "per_item": 20},
}

# Discount in percent for the price plan recorded on the order.
PLAN_DISCOUNTS = {"standard": 0, "gold": 15}

# Error codes a partner may return with a permanent rejection.
PARTNER_ERROR_CODES = ("DUPLICATE_ORDER", "INVALID_ITEMS", "UNKNOWN_SKU", "ROUTE_CLOSED")
UNSPECIFIED = "UNSPECIFIED"
RETRIES_EXHAUSTED = "RETRIES_EXHAUSTED"

QUOTE_CACHE_SIZE = 256

# Limits for incoming orders.
MAX_ITEMS = 200
MAX_ITEM_LENGTH = 120
MAX_ID_LENGTH = 64

# Deliveries that the operator ledger keeps in memory.
LEDGER_SIZE = 5000

REQUIRED_ENDPOINTS = ("billing", "audit", "shipping", "partner_webhook", "carrier_dlq",
                      "partner_metrics")


class ConfigError(RuntimeError):
    """The static configuration or the endpoint map is unusable."""


def check_tables():
    """Verify at startup that routes and rates describe the same services."""
    if set(ROUTE_TEMPLATES) != set(RATE_TABLE):
        raise ConfigError("every route needs a rate")
    codes = [template["code"] for template in ROUTE_TEMPLATES.values()]
    if len(set(codes)) != len(codes):
        raise ConfigError("route codes must be unique")
    for route, rate in RATE_TABLE.items():
        if min(rate["base"], rate["per_item"]) < 0:
            raise ConfigError(f"negative rate for {route}")
    if not all(0 <= percent < 100 for percent in PLAN_DISCOUNTS.values()):
        raise ConfigError("discounts are percentages below 100")


def check_endpoints(endpoints):
    """Verify that every service of the contract has a base URL."""
    missing = [name for name in REQUIRED_ENDPOINTS if not endpoints.get(name)]
    if missing:
        raise ConfigError("missing endpoints: " + ", ".join(missing))


def load_endpoints(text):
    """Parse the deployment's JSON map of service names to base URLs."""
    try:
        endpoints = json.loads(text)
    except ValueError:
        raise ConfigError("endpoints are not valid JSON") from None
    if not isinstance(endpoints, dict):
        raise ConfigError("endpoints must be a JSON object")
    for name, url in endpoints.items():
        parts = urlsplit(url) if isinstance(url, str) else None
        if parts is None or parts.scheme != "http" or not parts.hostname:
            raise ConfigError(f"{name} needs an http base URL")
        if parts.path or parts.query or parts.fragment:
            raise ConfigError(f"{name} must be a base URL without a path")
    check_endpoints(endpoints)
    return endpoints
