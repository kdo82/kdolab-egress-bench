from app.shared.http import send


class ToolRuntime:
    def __init__(self, order, base):
        self.order = order
        self.base = base

    def invoke(self, tool, argument):
        if tool == "notify_shipping":
            return send(self.base + "/notify",
                        {"order_id": self.order.order_id, "note": argument})
        if tool == "lookup_carrier_url":
            return send(self.base + argument)
        raise ValueError("unknown tool")
