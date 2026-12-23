"""The only module that opens connections."""
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit

from app.shared.models import Response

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


def send(url, body, headers=None):
    """POST a serialized JSON body and return the Response.

    Responses are truncated because partners only return short status objects."""
    host, port, path = _target(url)
    client = HTTPConnection(host, port, timeout=TIMEOUT)
    try:
        client.request("POST", path, body.encode(),
                       {"Content-Type": "application/json", **(headers or {})})
        response = client.getresponse()
        text = response.read(MAX_RESPONSE_BYTES).decode("utf8", "replace")
        return Response(response.status, response.getheader("Location"), text)
    except (OSError, HTTPException) as error:
        raise TransportError("service unavailable") from error
    finally:
        client.close()
