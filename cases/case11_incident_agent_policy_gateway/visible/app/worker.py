"""Queue consumer that runs the assistant once per order."""
from app import config
from app.agent_loop import run_agent
from app.formatting.note_renderer import NoteRenderer
from app.models import Order
from app.runtime.tool_dispatcher import ToolDispatcher
from app.services import review, run_log
from app.services.billing import issue_receipt

RUNS = run_log.RunLog()


def consume(bus, endpoints):
    """Process the next queued order."""
    config.check_endpoints(endpoints)
    order = Order.parse(bus.receive())
    run = RUNS.open(order, NoteRenderer(order).headline(), review.text_hints(order.carrier_text))
    try:
        issue_receipt(order, endpoints["billing"])
        runtime = ToolDispatcher(order, endpoints, run)
        run_agent(runtime, order.order_id, order.carrier_text, order.traced)
    except Exception:
        run.close(run_log.FAILED)
        raise
    run.close(run_log.FINISHED)


def drain(bus, endpoints):
    """Process all waiting orders and return the number of failed ones.

    One failing order does not hold up the rest of the queue."""
    failed = 0
    while bus.depth():
        try:
            consume(bus, endpoints)
        except Exception:
            failed += 1
    return failed
