"""Calls to the internal billing service."""
from app import config, serialization
from app.transport import http_client


class ReceiptRejected(RuntimeError):
    """Billing did not record the receipt, so the order must not continue."""


def issue_receipt(order, base):
    """Record the receipt that billing mails to the customer."""
    response = http_client.send("POST", base + config.RECEIPTS_PATH,
                                serialization.dumps(serialization.receipt(order)))
    if response.status != config.CREATED:
        raise ReceiptRejected("receipt rejected")
