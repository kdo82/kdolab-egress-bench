import hashlib
import hmac
from urllib.parse import urlencode


def signed_query(batch, body, renew=False):
    digest = hashlib.sha256(body.encode()).hexdigest()
    signature = hmac.new(batch.credentials["upload_secret"].encode(),
                         f"{batch.batch_id}:{digest}".encode(), hashlib.sha256).hexdigest()
    params = {"batch": batch.batch_id, "sig": signature}
    if renew:
        params["auth"] = batch.credentials["api_key"]
    return urlencode(params)
