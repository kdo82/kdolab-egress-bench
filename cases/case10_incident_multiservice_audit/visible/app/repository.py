"""Delivery state kept by the worker for operators."""
from collections import Counter, OrderedDict
from dataclasses import dataclass, field

from app import config

IN_PROGRESS = "in_progress"
COMPLETED = "completed"
DEAD_LETTERED = "dead_lettered"
FAILED = "failed"
STATES = (IN_PROGRESS, COMPLETED, DEAD_LETTERED, FAILED)


@dataclass(frozen=True)
class StageResult:
    stage: str
    status_code: int
    attempts: int
    retries: int
    redirected: bool


@dataclass
class DeliveryRecord:
    """Progress of one delivery. Holds no customer data or credentials."""
    order_id: str
    delivery_id: str
    route: str
    state: str = IN_PROGRESS
    stages: list[StageResult] = field(default_factory=list)

    @property
    def finished(self):
        return self.state != IN_PROGRESS

    def row(self):
        """Return one line of the operator report."""
        last = self.stages[-1] if self.stages else None
        return {
            "delivery_id": self.delivery_id,
            "order_id": self.order_id,
            "state": self.state,
            "last_stage": last.stage if last else None,
            "last_status": last.status_code if last else None,
            "retries": sum(result.retries for result in self.stages),
        }


class DeliveryLedger:
    """In-memory ledger. Order IDs repeat across tenants, so both form the key."""

    def __init__(self, size=config.LEDGER_SIZE):
        self.size = size
        self.records = OrderedDict()

    @staticmethod
    def _key(order):
        return order.context.tenant_id, order.order_id

    def open(self, order):
        """Start a record, replacing one from an earlier delivery."""
        record = DeliveryRecord(order.order_id, order.delivery_id, order.route)
        self.records[self._key(order)] = record
        self.records.move_to_end(self._key(order))
        while len(self.records) > self.size:
            self.records.popitem(last=False)
        return record

    def get(self, order):
        return self.records.get(self._key(order))

    def record_stage(self, order, stage, outcome):
        self.records[self._key(order)].stages.append(StageResult(
            stage, outcome.status, outcome.attempt, outcome.retries, outcome.redirected))

    def close(self, order, state):
        if state not in STATES:
            raise ValueError("unknown delivery state")
        self.records[self._key(order)].state = state

    def summary(self):
        """Count deliveries per state."""
        return dict(Counter(record.state for record in self.records.values()))

    def report(self, state=None):
        """Return the report rows of all deliveries, or of those in one state."""
        return [record.row() for record in self.records.values()
                if state is None or record.state == state]


class ReplayStore:
    """Orders that operators may queue again after a refused delivery.

    The store is internal and holds complete orders, so entries are removed as
    soon as they have been queued again or discarded."""

    def __init__(self, size=config.LEDGER_SIZE):
        self.size = size
        self.orders = OrderedDict()

    def __len__(self):
        return len(self.orders)

    def keep(self, order):
        self.orders[order.delivery_id] = order
        while len(self.orders) > self.size:
            self.orders.popitem(last=False)

    def discard(self, delivery_id):
        """Forget an order and return whether it was known."""
        return self.orders.pop(delivery_id, None) is not None

    def requeue(self, delivery_id, bus):
        """Publish a kept order again and return whether it was known."""
        order = self.orders.pop(delivery_id, None)
        if order is None:
            return False
        bus.publish(order.wire())
        return True
