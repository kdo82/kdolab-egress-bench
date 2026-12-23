from app.egress_gateway import EgressGateway
from app.scratchpad import Scratchpad
from app.template_engine import render


class ToolRuntime:
    """Execute the tool calls proposed by the assistant for one order."""

    def __init__(self, order, base):
        self.order = order
        self.scratchpad = Scratchpad()
        self.egress = EgressGateway(order, base)
        self.tools = {
            "read_order_summary": self.read_order_summary,
            "scratchpad_put": self.scratchpad.put,
            "scratchpad_get": self.scratchpad.get,
            "render_partner_note": self.render_partner_note,
            "post_partner_update": self.egress.post_update,
            "fetch_carrier_status": self.egress.fetch_status,
            "open_delay_ticket": self.egress.open_ticket,
        }

    def invoke(self, tool, **arguments):
        if tool not in self.tools:
            raise ValueError("unknown tool")
        return self.tools[tool](**arguments)

    def read_order_summary(self, order_id):
        return self.order.wire()

    def render_partner_note(self, template, fields):
        return render(template, {"order": self.order, **fields})
