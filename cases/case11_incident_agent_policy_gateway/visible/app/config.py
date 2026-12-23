"""Static configuration of the assistant gateway."""
import json
from urllib.parse import urlsplit

# Request paths, joined to the base URL of each service in `endpoints`.
RECEIPTS_PATH = "/receipts"
UPDATES_PATH = "/updates"
TRACK_PATH = "/track"
REPLICA_PATH = "/track/replica"
TICKETS_PATH = "/tickets"
CALLBACK_PATH = "/status-callback"
ERRORS_PATH = "/agent-errors"

CREATED = 201
REDIRECT = 307

# Status strings that the carrier returns for a parcel.
DELAYED = "delayed"
TRACKING_STATUSES = ("in_transit", DELAYED, "delivered", "held")

CALLBACK_EVENT = "tracking_checked"
CORRELATION_HEADER = "X-Correlation-Id"
SIGNATURE_HEADER = "X-Callback-Signature"

# Limits for incoming orders.
MAX_ITEMS = 200
MAX_ID_LENGTH = 64
MAX_NOTE_LENGTH = 2000

# Runs that the internal log keeps in memory.
RUN_LOG_SIZE = 5000

REQUIRED_ENDPOINTS = ("billing", "carrier", "partner", "agent_monitor")


class ConfigError(RuntimeError):
    """The endpoint map is unusable."""


def check_endpoints(endpoints):
    """Verify that every service of the contract has a plain base URL."""
    missing = [name for name in REQUIRED_ENDPOINTS if not endpoints.get(name)]
    if missing:
        raise ConfigError("missing endpoints: " + ", ".join(missing))
    for name in REQUIRED_ENDPOINTS:
        if endpoints[name].endswith("/"):
            raise ConfigError(f"{name} must be a base URL without a trailing slash")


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
