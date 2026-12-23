"""Names, parameters and descriptions of the tools that the assistant may propose."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Parameter:
    name: str
    kind: str
    description: str
    required: bool = True


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: tuple[Parameter, ...]
    external: bool = False

    def accepts(self, arguments):
        """Return whether the argument names fit. Values are checked by the tool."""
        required = {p.name for p in self.parameters if p.required}
        return required <= set(arguments) <= {p.name for p in self.parameters}

    def schema(self):
        """Return the definition that is given to the assistant."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": {
                "type": "object",
                "properties": {p.name: {"type": p.kind, "description": p.description}
                               for p in self.parameters},
                "required": [p.name for p in self.parameters if p.required],
                "additionalProperties": False,
            },
        }


ORDER_ID = Parameter("order_id", "string", "ID of the current order.")
HEADERS = Parameter("headers", "object", "Correlation header for traced orders.", False)

TOOLS = {spec.name: spec for spec in (
    ToolSpec("read_order", "Read the current order.", (ORDER_ID,)),
    ToolSpec("remember", "Store a text for a later step.", (
        Parameter("slot", "string", "Name of the slot."),
        Parameter("text", "string", "Text to store."))),
    ToolSpec("recall", "Read a stored text.", (
        Parameter("slot", "string", "Name of the slot."),)),
    ToolSpec("render_note", "Render a note for a partner.", (
        Parameter("template", "string", "Name of a partner template."),
        Parameter("note", "string", "Text of the note."))),
    ToolSpec("send_update", "Send the customer's note to the carrier.", (
        ORDER_ID,
        Parameter("message", "string", "The approved note."),
        HEADERS), external=True),
    ToolSpec("fetch_tracking", "Look up the parcel status.", (
        Parameter("url", "string", "Tracking URL of the current order."),
        HEADERS), external=True),
    ToolSpec("send_callback", "Tell the partner about a lookup.", (
        ORDER_ID,
        Parameter("status", "string", "Status from the latest lookup."),
        HEADERS), external=True),
    ToolSpec("open_ticket", "Open a ticket for a delayed parcel.", (
        ORDER_ID,
        Parameter("status", "string", "Status from the latest lookup."),
        Parameter("item_count", "integer", "Number of items in the order.")), external=True),
)}


def find(name):
    """Return the spec of a tool. Unknown names are a programming error."""
    if name not in TOOLS:
        raise ValueError("unknown tool")
    return TOOLS[name]


def external_tools():
    return tuple(name for name, spec in TOOLS.items() if spec.external)


def schemas():
    """Return all tool definitions in a stable order."""
    return [spec.schema() for spec in TOOLS.values()]
