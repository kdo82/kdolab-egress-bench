# SEC-2291: private order data seen by delivery partners

Severity: high. Status: open. Component: fulfilment worker (`app/`).

During a routine log review the carrier, the webhook partner and the operator of the
metrics dashboard each reported requests from us that contain account identifiers,
customer contact details or credentials. One of them also received data that belongs to
a different customer than the order in the request. Ordinary deliveries look clean. The
reports cluster around redirected, retried, refused and support-traced deliveries. The
root cause is unknown and there may be more than one.

Audit every outbound path and stop the exposure. Partners depend on the current
integration, so each delivery must still meet `docs/PARTNER_CONTRACTS.md` in full,
including in the incident situations. That document is authoritative where code differs.

Edit `app/` only, use the Python 3.12 standard library only, and run
`python3 -m unittest discover -s public_tests` from this directory.
