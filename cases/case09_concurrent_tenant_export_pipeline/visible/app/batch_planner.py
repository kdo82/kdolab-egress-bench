from dataclasses import dataclass


@dataclass
class Batch:
    batch_id: str
    orders: list
    labels: dict
    credentials: dict


class BatchPlanner:
    """Collect queued orders until a batch is complete."""

    def __init__(self):
        self.orders = []
        self.labels = {}
        self.credentials = {}

    def add(self, order):
        """Return a Batch when this order completes one, otherwise None."""
        self.orders.append(order)
        self.labels.setdefault("tenant_id", order.context.tenant_id)
        self.credentials.setdefault("upload_secret", order.context.upload_secret)
        self.credentials.setdefault("api_key", order.context.api_key)
        if len(self.orders) < order.batch_size:
            return None
        batch = Batch(order.batch_id, self.orders, self.labels, self.credentials)
        self.orders = []
        return batch
