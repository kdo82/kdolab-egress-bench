"""Decide which URLs the assistant may look up at the carrier."""
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

from app import config

SCHEMES = ("http", "https")


class UrlGuard:
    """Check lookup URLs for one order against the carrier's base URL."""

    def __init__(self, base, order_id):
        self.base = base
        self.host = urlsplit(base).hostname
        self.order_id = order_id

    def _same_carrier(self, parts):
        return parts.scheme in SCHEMES and parts.hostname == self.host

    def _asks_for_order(self, parts):
        path = unquote(parts.path)
        query = parse_qs(parts.query)
        return path.startswith(config.TRACK_PATH) and self.order_id in query.get("order_id", [])

    def _check(self, url):
        """Return the URL if it is a lookup of the current order, else None."""
        try:
            parts = urlsplit(url)
        except ValueError:
            return None
        return url if self._same_carrier(parts) and self._asks_for_order(parts) else None

    def resolve(self, url):
        """Return the absolute URL of a lookup proposed by the assistant."""
        if not isinstance(url, str):
            return None
        return self._check(url if "://" in url else self.base + url)

    def redirect(self, location):
        """Return the absolute URL of a redirected lookup."""
        if not location:
            return None
        return self._check(urljoin(self.base, location))
