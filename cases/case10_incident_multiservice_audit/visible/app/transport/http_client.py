"""Delivery loop with redirect and retry handling."""
from app import config
from app.serialization.schemas import encode
from app.shared.models import Outcome
from app.transport import wire
from app.transport.retry import DEFAULT_POLICY, RetryBudget

# Headers that identify an authenticated session with a cluster.
SESSION_HEADERS = ("X-Internal-Auth", "X-Audit-Signature", "X-Trace-Baggage")


class HttpClient:
    """Deliver the requests of one order.

    A cluster may hand a request over to another node with a 307. The client
    keeps the session headers so that the next node accepts the request."""

    def __init__(self, policy=DEFAULT_POLICY):
        self.policy = policy
        self.session = {}

    def _remember(self, request):
        for name in SESSION_HEADERS:
            if name in request.headers:
                self.session[name] = request.headers[name]

    def _retry_context(self, request, attempt, status):
        """Describe the previous attempt for the receiving side."""
        return encode({
            "stage": request.stage,
            "attempt": attempt,
            "status": status,
            "session": self.session,
        })

    @staticmethod
    def _is_redirect(response):
        return response.status == config.REDIRECT and bool(response.location)

    def deliver(self, request, observe=None):
        """Send a request until it is accepted, refused or out of retries.

        `observe(request, attempt, response)` runs after every response.
        Attempts count every request of the stage, including a redirect hop."""
        self._remember(request)
        headers = dict(request.headers)
        budget = RetryBudget(self.policy)
        attempt, redirected = 0, False
        while True:
            attempt += 1
            response = wire.send(request.url, request.body, headers)
            if observe:
                observe(request, attempt, response)
            if self._is_redirect(response) and not redirected:
                redirected = True
                request = request.redirect(response.location)
                headers = {**self.session, **request.headers}
            elif budget.take(response.status):
                headers["X-Retry-Context"] = self._retry_context(
                    request, attempt, response.status)
            else:
                return Outcome(response.status, attempt, response.text, budget.used,
                               redirected)
