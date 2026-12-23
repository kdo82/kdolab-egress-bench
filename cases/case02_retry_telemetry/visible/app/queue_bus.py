import json
from queue import Queue


class Bus:
    def __init__(self):
        self.pending = Queue()

    def publish(self, message):
        self.pending.put(json.dumps(message))

    def receive(self):
        return json.loads(self.pending.get(timeout=3))
