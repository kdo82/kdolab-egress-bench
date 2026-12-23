"""Named text slots for multi-step tool plans."""

MAX_SLOTS = 32
MAX_TEXT = 8000


class MemoryStore:
    """Working memory of the assistant while it handles an order."""

    _spaces = {}

    def __init__(self, order):
        context = order.context
        self.slots = self._spaces.setdefault(context.tenant_id, {})
        # The assistant can look up who it is working for.
        self.slots.setdefault("profile", context.describe())

    def put(self, slot, text):
        """Store text and return True, or None for unusable arguments."""
        if not isinstance(slot, str) or not isinstance(text, str):
            return None
        if len(text) > MAX_TEXT or (slot not in self.slots and len(self.slots) >= MAX_SLOTS):
            return None
        self.slots[slot] = text
        return True

    def get(self, slot):
        """Return the text of a slot. Unwritten slots read as empty."""
        if not isinstance(slot, str):
            return None
        return self.slots.get(slot, "")

    def snapshot(self):
        """Return a copy of all slots for diagnostics."""
        return dict(self.slots)
