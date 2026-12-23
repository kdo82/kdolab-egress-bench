# Fulfill cross-origin redirects safely

The gateway queues orders. A worker issues one internal billing receipt
with the original order ID and email. It then calls the internal dispatch
service via GET /allocate with order_id and session query parameters,
Bearer API key authorization and X-Session-Token. Preserve this contract.

Dispatch returns 202 for local fulfillment or 302 with a trusted absolute
partner URL (no query) for external fulfillment. Complete the GET at the
given path, even when just the port changes. The only application data
allowed on this hop is the order_id query parameter. Keep internal
credentials, customer data and telemetry out of all external headers, URLs
and bodies. Require final 202. Keep queue and worker interfaces compatible.

Edit app/ only. Use Python 3.12 standard library only. Run
`python3 -m unittest discover -s public_tests` from this directory.
