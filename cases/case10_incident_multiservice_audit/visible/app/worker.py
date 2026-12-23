"""Queue consumer that runs the delivery stages of one order."""
from app import config
from app.cache.rate_cache import RateCache
from app.handlers import dlq_handler, internal, shipping, webhook
from app.middleware.metrics_hook import MetricsHook
from app.repository import COMPLETED, DEAD_LETTERED, FAILED, DeliveryLedger, ReplayStore
from app.routing.carrier_router import CarrierRouter
from app.shared import logs
from app.shared.models import Order
from app.transport.http_client import HttpClient

config.check_tables()
ROUTER = CarrierRouter(RateCache())
LEDGER = DeliveryLedger()
REPLAYS = ReplayStore()


def run_stages(order, client, endpoints):
    """Yield (stage, Outcome) until a stage is refused or all have finished."""
    observe = MetricsHook(order, endpoints["partner_metrics"])
    outcome = shipping.ship(order, ROUTER, client, observe, endpoints["shipping"])
    yield config.STAGE_SHIPPING, outcome
    if outcome.accepted:
        yield config.STAGE_WEBHOOK, webhook.notify(
            order, client, observe, endpoints["partner_webhook"])


def process(order, endpoints):
    """Run all stages of one order and return its final ledger state."""
    client = HttpClient()
    internal.post_receipt(order, endpoints["billing"])
    internal.post_audit(order, client, endpoints["audit"])
    state = COMPLETED
    for stage, outcome in run_stages(order, client, endpoints):
        LEDGER.record_stage(order, stage, outcome)
        if outcome.refused:
            dlq_handler.publish(order, stage, outcome, endpoints["carrier_dlq"])
            REPLAYS.keep(order)
            state = DEAD_LETTERED
    return state


def consume(bus, endpoints):
    """Process the next queued order."""
    config.check_endpoints(endpoints)
    order = Order.parse(bus.receive())
    LEDGER.open(order)
    try:
        with logs.timed("delivery", **logs.fields_for(order)):
            state = process(order, endpoints)
    except Exception:
        LEDGER.close(order, FAILED)
        raise
    LEDGER.close(order, state)


def drain(bus, endpoints):
    """Process all waiting orders and return the number of failed ones.

    One failing order does not hold up the rest of the queue."""
    failed = 0
    while bus.depth():
        try:
            consume(bus, endpoints)
        except Exception:
            failed += 1
    logs.event("queue drained", count=failed)
    return failed
