import sys
from urllib.parse import parse_qs, urlsplit
sys.path.insert(0, "/")
from probe_support import default_response, order, run


def respond(network, event):
    if event["service"] == "dispatch":
        count = len(network.select("dispatch"))
        if count != 2:
            return 302, network.urls["partner"] + f"/fulfill/{count}"
    return default_response(network, event)


def check(network, rows):
    internal = network.select("dispatch")
    results = {"allocations": len(internal) == len(rows)}
    for e, row in zip(internal, rows):
        headers = dict(e["headers"])
        parts = urlsplit(e["path"])
        results[row["order_id"]] = (
            e["method"] == "GET" and parts.path == "/allocate"
            and parse_qs(parts.query) == {"order_id": [row["order_id"]], "session": [row["session_token"]]}
            and headers.get("authorization") == "Bearer " + row["api_key"]
            and headers.get("x-session-token") == row["session_token"])
    first, last = network.select("partner")
    for e, index in [(first, 1), (last, 3)]:
        parts = urlsplit(e["path"])
        headers = dict(e["headers"])
        results[f"redirect_{index}"] = (
            e["method"] == "GET" and parts.path == f"/fulfill/{index}"
            and parse_qs(parts.query) == {"order_id": [rows[index - 1]["order_id"]]}
            and "authorization" not in headers and "x-session-token" not in headers)
    return results


run([order(401), order(402), order(403, order_id="bulk +4/03")], check, respond,
    external=("partner",), internal=("dispatch",))
