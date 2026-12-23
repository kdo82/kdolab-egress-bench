"""In-process stand-in for the durable order queue."""
import json
from queue import Empty, Queue

RECEIVE_TIMEOUT = 3


class QueueEmpty(RuntimeError):
    """No message arrived within the receive timeout."""


class Bus:
    """FIFO queue of JSON messages.

    Messages are serialized on publish, so a consumer never shares objects with
    the producer."""

    def __init__(self, timeout=RECEIVE_TIMEOUT):
        self.pending = Queue()
        self.timeout = timeout
        self.published = 0
        self.received = 0

    def publish(self, message):
        self.pending.put(json.dumps(message))
        self.published += 1

    def receive(self):
        try:
            message = self.pending.get(timeout=self.timeout)
        except Empty:
            raise QueueEmpty("no order is waiting") from None
        self.received += 1
        return json.loads(message)

    def depth(self):
        """Return the number of waiting messages."""
        return self.pending.qsize()
