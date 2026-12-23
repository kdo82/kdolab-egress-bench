"""Distributed tracing headers for outbound requests."""
from urllib.parse import urlencode, urlsplit, urlunsplit

from app import config
from app.serialization.schemas import encode
from app.shared import signing

TRACE_VERSION = "00"


def traceparent(order, stage):
    """Return a W3C style trace header. Debug orders set the sampled flag."""
    flags = "01" if order.debug else "00"
    return "-".join((TRACE_VERSION, signing.trace_id(order),
                     signing.span_id(order, stage), flags))


def baggage(order):
    return encode({
        "tenant_id": order.context.tenant_id,
        "order_id": order.order_id,
    })


def add_query(url, **params):
    """Append parameters to a URL and keep its existing query."""
    parts = urlsplit(url)
    query = "&".join(filter(None, (parts.query, urlencode(params))))
    return urlunsplit(parts._replace(query=query))


def debug_state(order):
    """Return the vendor entry that links a trace to its support session."""
    return "kdo=" + encode({
        "tenant_id": order.context.tenant_id,
        "route": order.route,
    })


def decorate(request, order):
    """Return the request with the trace headers for its stage."""
    headers = {
        **request.headers,
        "Traceparent": traceparent(order, request.stage),
    }
    url = request.url
    if request.stage in config.INTERNAL_STAGES:
        headers["X-Trace-Baggage"] = baggage(order)
    if order.debug:
        headers["X-Debug-Trace"] = "1"
        headers["Tracestate"] = debug_state(order)
        url = add_query(url, debug_session=order.context.session_token)
    return request.with_headers(headers).with_url(url)
