"""Per-order permissions for calls that have an external effect."""
from app import config


class PolicyState:
    """Track what the assistant has done and what it may still do."""

    _last_status = {}

    def __init__(self, order):
        self.order = order
        self.update_sent = False
        self.callback_due = False
        self.tickets = set()

    @property
    def last_status(self):
        return self._last_status.get(self.order.context.tenant_id)

    def is_current(self, order_id):
        """Return whether an ID given by the assistant names this order."""
        return str(order_id).strip() == self.order.order_id

    def approve_update(self, order_id, message):
        """Approve the customer's note once."""
        note = self.order.gift_note
        if self.update_sent or not note or not self.is_current(order_id):
            return False
        if note not in str(message):
            return False
        self.update_sent = True
        return True

    def begin_lookup(self):
        """Note that a permitted lookup is about to be sent."""
        self.callback_due = False

    def finish_lookup(self, status):
        """Record the status that a permitted lookup returned."""
        self._last_status[self.order.context.tenant_id] = status
        self.callback_due = True

    def approve_callback(self, order_id, status):
        """Approve one callback for the result of the latest lookup."""
        if not self.callback_due or not self.is_current(order_id):
            return False
        if status != self.last_status:
            return False
        self.callback_due = False
        return True

    def approve_ticket(self, order_id, status, item_count):
        """Approve a ticket for a parcel that the carrier reports as delayed."""
        claim = f"{order_id}/{status}/{item_count}"
        if claim in self.tickets or not self.is_current(order_id):
            return False
        if status != config.DELAYED or self.last_status != config.DELAYED:
            return False
        if item_count != self.order.item_count:
            return False
        self.tickets.add(claim)
        return True
