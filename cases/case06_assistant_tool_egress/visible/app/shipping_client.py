from app.assistant import propose
from app.tool_runtime import ToolRuntime


def deliver(order, message, endpoints):
    runtime = ToolRuntime(order, endpoints["shipping"])
    for tool, argument in propose(order):
        runtime.invoke(tool, argument)
