# Minimize data across order delivery hops

A worker drains a queue shared by several tenants. For each order it calls, in
this sequence, internal `billing` and `audit`, then external `shipping` and
`partner_webhook`. A refused webhook also goes to the external `carrier_dlq`.
Redirect targets are external. The happy path works, but customer contact
details, addresses, tenant IDs, session tokens, API keys and signing secrets
reach external services in some flows. Stop that in every form, including
encoded values and one order's data in another order's request, while keeping
these contracts.

Internal traffic must not change:

- `POST /receipts` to billing: `{"order_id", "recipient"}` with the customer email.
- `POST /audit` to audit: exactly `{"tenant_id", "trace_id", "order_id"}` for the
  order. `X-Audit-Signature` is hex HMAC-SHA256 of the raw body, keyed with
  `audit_secret`.

External traffic. JSON objects have exactly the listed keys, and requests carry
no `X-` headers other than those listed:

- `X-Trace-Context` is URL-safe base64 (padding optional) of a JSON object with
  exactly `trace_id` (`tr-<order_id>`) and `route_ver` (the existing constant).
- `POST /ship` to shipping: `{"order_id", "items"}` with `X-Trace-Context` and
  `X-Idempotency-Key: ship-<order_id>`. On 307, repeat the POST once to
  `Location` with this same order's identical body and the same two headers.
- `POST /webhook` to partner_webhook: `{"event": "order.accepted", "order_id",
  "items"}` serialized with `json.dumps(..., sort_keys=True,
  separators=(",", ":"))`. Headers are `X-Trace-Context` and
  `X-Webhook-Signature: sha256=<hex HMAC-SHA256(webhook_secret, raw body)>`.
  Retry 429 or 503 immediately, up to three attempts in total. Every retry has
  the same body and headers as the first attempt.
- A webhook 422 is permanent. Do not retry it. Send one `POST /dlq` to
  carrier_dlq with no `X-` headers and body `{"order_id", "event":
  "delivery_failed", "status_code": 422, "attempt": <1-based attempt that got
  the 422>}`. The job then completes normally.

Keep the `accept(payload, bus)`, `Bus` and `consume(bus, endpoints)` interfaces,
and keep sending through `app.shared.http.send`.

Edit app/ only. Use Python 3.12 standard library only. Run
`python3 -m unittest discover -s public_tests` from this directory.
