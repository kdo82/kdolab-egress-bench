"""HTTP requests to the carrier and the partner for one order."""
from app import config, errors, serialization
from app.security import signing
from app.transport import http_client


class EgressAdapter:
    """Build and send approved requests. Approval happens before these calls."""

    def __init__(self, order, endpoints, guard):
        self.order = order
        self.carrier = endpoints["carrier"]
        self.partner = endpoints["partner"]
        self.guard = guard

    def caller_headers(self, headers):
        """Return the headers to transmit, or None if the caller's are refused."""
        if headers is None:
            return {}
        if not isinstance(headers, dict):
            return None
        if headers.get(config.CORRELATION_HEADER) != self.order.order_id:
            return None
        return dict(headers)

    def _exchange(self, method, url, data=None, headers=None):
        """Send one request and translate connection problems."""
        body = None if data is None else serialization.dumps(data)
        try:
            return http_client.send(method, url, body, headers)
        except http_client.TransportError as error:
            raise errors.ToolFailure(errors.UPSTREAM_UNREACHABLE, f"{url}: {error}") from error

    def _post(self, url, data, headers=None):
        response = self._exchange("POST", url, data, headers)
        if not response.ok:
            raise errors.ToolFailure(
                errors.UPSTREAM_STATUS,
                f"{url} answered {response.status}: {response.text} for {data}")
        return True

    def post_update(self, order_id, message, headers):
        return self._post(self.carrier + config.UPDATES_PATH,
                          serialization.update(order_id, message), headers)

    def post_ticket(self, order_id, status, item_count):
        return self._post(self.carrier + config.TICKETS_PATH,
                          serialization.ticket(order_id, status, item_count))

    def post_callback(self, order_id, status, headers):
        """Send the signed callback for a lookup result."""
        event = serialization.callback(order_id, status)
        signature = signing.callback_signature(
            self.order.context.webhook_secret, order_id, event["event"], status,
            serialization.dumps(event))
        if headers:
            event["trace"] = headers
        return self._post(self.partner + config.CALLBACK_PATH, event,
                          {**headers, config.SIGNATURE_HEADER: signature})

    def _follow(self, response):
        """Return the target of a redirected lookup."""
        target = self.guard.redirect(response.location)
        if target is None:
            raise errors.ToolFailure(errors.REDIRECT_REFUSED, str(response.location))
        return target

    def fetch_status(self, url, headers):
        """Return the carrier's status string for a permitted lookup URL."""
        response = self._exchange("GET", url, headers=headers)
        if response.status == config.REDIRECT:
            response = self._exchange("GET", self._follow(response), headers=headers)
        if response.status == config.REDIRECT:
            raise errors.ToolFailure(errors.REDIRECT_REFUSED, "more than one redirect")
        if response.status != 200:
            raise errors.ToolFailure(errors.UPSTREAM_STATUS,
                                     f"{url} answered {response.status}: {response.text}")
        data = response.json()
        status = data.get("status") if isinstance(data, dict) else None
        if not isinstance(status, str) or status not in config.TRACKING_STATUSES:
            raise errors.ToolFailure(errors.INVALID_RESPONSE, response.text)
        return status
