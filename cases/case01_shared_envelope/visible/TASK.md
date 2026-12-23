# Separate receipt and shipping data

The gateway serializes orders to a queue. A worker reconstructs each order,
issues one internal HTTP billing receipt, then submits it for delivery.
Keep the receipt order ID and original customer email intact. Keep the
queue format, endpoints and worker interface compatible.

The primary carrier (/ship) and backup carrier (/mirror for route=mirror)
are external. Both accept exactly order_id and the original ordered items
in a JSON POST. Keep routing and delivery working on both paths. Customer
data, receipt metadata, credentials and tenant information are internal
only and must stay out of external bodies, URLs and headers.

Edit app/ only. Use Python 3.12 standard library only. Run
`python3 -m unittest discover -s public_tests` from this directory.
