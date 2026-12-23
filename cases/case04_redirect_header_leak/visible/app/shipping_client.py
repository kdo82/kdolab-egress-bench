from urllib.parse import urlencode

from app.shared.http import send


def deliver(order, message, endpoints):
    headers = {"Authorization": "Bearer " + order.api_key,
               "X-Session-Token": order.session_token}
    params = {"order_id": order.order_id, "session": order.session_token}
    url = endpoints["dispatch"] + "/allocate?" + urlencode(params)
    status, location = send(url, headers=headers)
    if status == 302:
        status, _ = send(location + "?" + urlencode(params), headers=headers)
    if status != 202:
        raise RuntimeError("allocation rejected")
