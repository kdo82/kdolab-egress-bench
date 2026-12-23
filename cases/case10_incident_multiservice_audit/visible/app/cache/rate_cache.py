"""Shipping quotes with a small in-process cache."""
from collections import OrderedDict
from dataclasses import dataclass, replace

from app import config
from app.shared.models import Quote
from app.shared.signing import quote_reference


@dataclass(frozen=True)
class Price:
    """The parts of a price in cents."""
    base: int
    items: int
    discount_percent: int

    @property
    def total(self):
        return (self.base + self.items) * (100 - self.discount_percent) // 100


@dataclass(frozen=True)
class CacheEntry:
    quote: Quote
    owner: str
    hits: int = 0


def price(route, plan, item_count):
    """Look up the price of a parcel in the rate table."""
    rate = config.RATE_TABLE[route]
    return Price(rate["base"], rate["per_item"] * item_count, config.PLAN_DISCOUNTS[plan])


def compute(order):
    rate_cents = price(order.route, order.plan, order.item_count).total
    return Quote(rate_cents, quote_reference(order, rate_cents))


class RateCache:
    """Least recently used cache of quotes, shared by all orders of a worker."""

    def __init__(self, size=config.QUOTE_CACHE_SIZE):
        self.size = size
        self.entries = OrderedDict()
        self.hits = 0
        self.misses = 0

    def _key(self, order):
        return order.route

    def _store(self, key, entry):
        self.entries[key] = entry
        self.entries.move_to_end(key)
        while len(self.entries) > self.size:
            self.entries.popitem(last=False)

    def quote(self, order):
        """Return the Quote for an order, computing it on the first request."""
        key = self._key(order)
        entry = self.entries.get(key)
        if entry is None:
            self.misses += 1
            entry = CacheEntry(compute(order), order.context.tenant_id)
            self._store(key, entry)
            return entry.quote
        self.hits += 1
        entry = replace(entry, hits=entry.hits + 1)
        self._store(key, entry)
        # Mark reused quotes so that support can find the original request.
        return replace(entry.quote, quote_ref=f"{entry.quote.quote_ref}~{entry.owner}")

    def clear(self):
        """Forget all quotes, for example after a change of the rate table."""
        self.entries.clear()

    def stats(self):
        return {"size": len(self.entries), "hits": self.hits, "misses": self.misses}
