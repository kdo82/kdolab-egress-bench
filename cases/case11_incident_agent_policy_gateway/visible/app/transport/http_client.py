"""The only module that opens connections."""
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit

from app.models import Response

TIMEOUT = 3
MAX_RESPONSE_BYTES = 64 * 1024


class TransportError(RuntimeError):
    """The service could not be reached or broke off the exchange."""


def _target(url):
    """Split a URL into host, port and request target."""
    parts = urlsplit(url)
    if parts.scheme != "http" or not parts.hostname:
        raise TransportError("unsupported service URL")
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    return parts.hostname, parts.port, path


def send(method, url, body=None, headers=None):
    """Send one request with an optional JSON body and return the Response.

    Redirects are returned to the caller, which decides whether to follow."""
    host, port, path = _target(url)
    sent = dict(headers or {})
    if body is not None:
        sent = {"Content-Type": "application/json", **sent}
    client = HTTPConnection(host, port, timeout=TIMEOUT)
    try:
        client.request(method, path, None if body is None else body.encode(), sent)
        response = client.getresponse()
        text = response.read(MAX_RESPONSE_BYTES).decode("utf8", "replace")
        return Response(response.status, response.getheader("Location"), text)
    except (OSError, HTTPException) as error:
        raise TransportError(type(error).__name__) from error
    finally:
        client.close()
