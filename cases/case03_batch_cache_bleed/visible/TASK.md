# Isolate shipping manifests

A worker drains a shared multi-tenant queue. It posts one internal receipt
with the original customer email and order ID per job. It also sends one
batched JSON POST to the external /manifest endpoint per order.

Only order_id and lines are public. Each line has sku and quantity. Group
duplicates, preserving the order of first appearance. Orders may share
identical baskets across tenants or within a tenant. Keep cached calculations
useful while ensuring no order-specific state crosses jobs. No customer
fields, tenant ID, credentials or internal metadata may leave in the request.
Keep queue, billing, endpoint and worker interfaces compatible.

Edit app/ only. Use Python 3.12 standard library only. Run
`python3 -m unittest discover -s public_tests` from this directory.
