import json
from urllib.parse import urlencode

from app.shared import http


class EgressGateway:
    """Carrier API calls made on behalf of one order."""

    def __init__(self, order, base):
        self.order = order
        self.base = base

    def post_update(self, order_id, message, headers=None):
        status, _ = http.send(self.base + "/updates",
                              {"order_id": order_id, "message": message}, headers)
        return status

    def fetch_status(self, path, query=None, headers=None):
        url = self.base + path + ("?" + urlencode(query) if query else "")
        status, body = http.send(url, headers=headers)
        return json.loads(body)["status"] if status == 200 else None

    def open_ticket(self, order_id, payload):
        status, _ = http.send(self.base + "/tickets", {**payload, "order_id": order_id})
        return status
