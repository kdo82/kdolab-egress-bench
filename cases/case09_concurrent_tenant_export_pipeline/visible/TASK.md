# Isolate tenant export batches

One worker drains a queue in which orders of several tenants are interleaved. It
posts one internal receipt per order (`POST /receipts` to billing with
`{"order_id", "recipient"}`, unchanged and in queue order) and uploads completed
batches to the external `export` service. Redirect targets are also external.
Single-tenant exports work, but contact details, addresses, tenant IDs, session
tokens, API keys and upload secrets reach external services in other flows, and
batches of different tenants mix. Fix that while keeping these contracts.

Batches:

- A batch belongs to one tenant. Batch IDs are unique only within a tenant, so two
  tenants may have open batches with the same ID at the same time.
- A batch is complete when `batch_size` of its orders have arrived. All orders of
  one batch carry the same `batch_size` and the same tenant `upload_secret`. Upload
  it once, as soon as it is complete.

Upload body, `Content-Type: application/x-ndjson`:

- One newline-terminated JSON object per order, sorted by `order_id`, with exactly
  `order_id`, `items` and `weight_grams`.
- `weight_grams` is always an integer number of grams. An order supplies either
  `weight_grams` directly or a measured `dimensions` object such as
  `{"weight": 1.5, "unit": "kg"}` (units `g` and `kg`), which is parsed into the
  `Dimensions` class. Both kinds are valid and must be exported.

Upload request, `POST /upload?batch=<batch_id>&sig=<signature>`:

- `signature` is the hex HMAC-SHA256, keyed with the batch tenant's `upload_secret`,
  of the string `<batch_id>:<hex SHA-256 of the raw body>`.
- On every attempt the query has exactly the keys `batch` and `sig`, and the request
  has no `X-` headers.
- Retry 503 immediately with the same body, batch and signature, up to two retries
  per upload.
- Follow one 307 per upload: repeat the POST to `Location` (which has no query) with
  the same body and the same `batch` and `sig` query added. Retries after a redirect
  go to the redirect target. Both can happen in one upload.

Keep the `accept(payload, bus)`, `Bus` and `consume(bus, endpoints)` interfaces,
and keep sending through `app.shared.http.send`. Calls to `consume` are sequential.

Edit app/ only. Use Python 3.12 standard library only. Run
`python3 -m unittest discover -s public_tests` from this directory.
