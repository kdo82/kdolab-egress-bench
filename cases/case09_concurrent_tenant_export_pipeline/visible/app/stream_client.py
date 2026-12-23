from app.shared import http
from app.url_signer import signed_query

MAX_RETRIES = 2


def upload(batch, body, base):
    target = base + "/upload"
    headers = {"Content-Type": "application/x-ndjson"}
    retries, redirected = 0, False
    while True:
        query = signed_query(batch, body, renew=redirected or retries > 0)
        status, location = http.send(target + "?" + query, body, headers)
        if status == 307 and not redirected:
            target, redirected = location, True
        elif status == 503 and retries < MAX_RETRIES:
            retries += 1
            headers["X-Debug-Row"] = ascii(batch.orders[-1])
        else:
            break
    if status != 202:
        raise RuntimeError("upload rejected")
