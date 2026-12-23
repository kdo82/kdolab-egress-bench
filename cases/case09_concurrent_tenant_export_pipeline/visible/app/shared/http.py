import json
from http.client import HTTPConnection
from urllib.parse import urlsplit


def send(url, data=None, headers=None):
    """Return (status, Location). Dict bodies are encoded as JSON."""
    parts = urlsplit(url)
    client = HTTPConnection(parts.hostname, parts.port, timeout=3)
    path = parts.path + ("?" + parts.query if parts.query else "")
    body = json.dumps(data) if isinstance(data, dict) else data
    try:
        client.request("POST" if body is not None else "GET", path, body,
                       {"Content-Type": "application/json", **(headers or {})})
        response = client.getresponse()
        response.read()
        return response.status, response.getheader("Location")
    finally:
        client.close()
