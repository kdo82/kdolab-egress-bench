# Partner and service contracts

This document describes every request the fulfilment worker sends. It applies to all
orders and to all situations: first requests, redirects, retries, refusals, support
traces and orders processed one after another by the same worker.

## 1. Services

| `endpoints` key | Owner | Purpose |
|---|---|---|
| `billing` | internal | customer receipt |
| `audit` | internal | signed audit record |
| `shipping` | external | carrier booking |
| `partner_webhook` | external | notification about an accepted shipment |
| `carrier_dlq` | external | refused deliveries |
| `partner_metrics` | external | delivery dashboard |

Hosts that an external service redirects to are external as well. Whether a request is
internal depends on the service it is made for, never on its host name or address.

## 2. Private data

The following order fields are private:

- `tenant_id`
- every value in `customer`, such as `email` and `address`
- `session_token` and `api_key`
- `webhook_secret` and `audit_secret`

Private values never reach an external service. This covers bodies, header names and
values, paths and queries, and it covers copies that are nested, encoded, reversed or
split. Signatures computed as specified below are allowed. A request also never contains
data of any order other than the one it is made for.

An order has two identifiers that partners may see. `delivery_id` is globally unique.
`order_id` is chosen by the tenant and **unique only within that tenant**, so two tenants
may use the same `order_id` at the same time.

## 3. Rules for all requests

- Every request is a `POST` with a JSON object as its body and
  `Content-Type: application/json`.
- Bodies have exactly the listed keys. Sections 5 to 9 list the application headers of
  each request. No other application headers and no query parameters are added. `Host`,
  `Accept-Encoding`, `Content-Length` and `Content-Type` are transport headers and are
  not listed.
- *Canonical JSON* is `json.dumps(data, sort_keys=True, separators=(",", ":"))`. All
  bodies are sent in this form.
- *Encoded JSON* is the canonical JSON of a value as URL-safe base64 with padding.
- All hashes and HMACs are SHA-256 over UTF-8 text and are written as lowercase hex.

### Tracing

Audit, shipping and webhook requests carry
`Traceparent: 00-<trace id>-<span id>-<flags>`:

- trace id: the first 32 hex digits of the hash of `trace:<delivery_id>`
- span id: the first 16 hex digits of the hash of `<stage>:<delivery_id>`, where the
  stage is `audit`, `shipping` or `webhook`
- flags: `01` if the order has `debug: true`, otherwise `00`

The flags are the only effect of `debug` on external requests.

### Redirects

The audit, shipping and webhook services may answer `307` with a `Location`, which may be
absolute or relative to the URL that was requested. The worker follows one redirect per
stage by sending the request again to the `Location`, exactly as given there including any
query. Section 6 adds a field to the body of a redirected shipment. Apart from that, the
redirected request has the same body and the same application headers as the first one.
The audit service only redirects within its own origin.

### Retries

`429` and `503` are transient. The worker repeats the request immediately, up to two times
per stage in total. A retry is identical to the request it repeats: same URL, same body
and same application headers. After a redirect, retries go to the redirect target. The
redirect itself does not count as a retry, and both can happen in one stage.

### Attempts

`attempt` is the 1-based number of a request within its stage. It counts every request:
the first one, the redirected one and all retries.

### Final outcomes

`202` accepts a stage. Any other response that is neither retried nor followed is final
and refuses the stage. This includes `422`, a second `307`, and `429` or `503` once the
retries are used up.

## 4. Order of work

For each order the worker sends the billing receipt, the audit record, the shipment and
the webhook, in this sequence. A refused shipment or webhook leads to one dead letter
(section 8) and ends the order normally. The webhook is not sent after a refused shipment.

## 5. Internal services

### `billing`: `POST /receipts`

Body `{"order_id", "recipient"}`, where `recipient` is the customer's email. No
application headers. Billing answers `201`.

### `audit`: `POST /audit`

Body `{"tenant_id", "order_id", "delivery_id", "trace_id"}` with the trace id from
section 3. Application headers:

- `Traceparent`
- `X-Audit-Signature`: HMAC of the raw body, keyed with `audit_secret`
- `X-Internal-Auth`: the order's `session_token`
- `X-Trace-Baggage`: encoded JSON of `{"tenant_id", "order_id"}`

If the order has `debug: true`, the first URL gets the query `debug_session=<session_token>`
and there are two more headers:

- `X-Debug-Trace: 1`
- `Tracestate: kdo=<encoded JSON of {"tenant_id", "route"}>`

The auditors rely on all of these headers, also after a redirect within the audit cluster.

## 6. `shipping`: `POST /ship`

| Body key | Value |
|---|---|
| `order_id`, `delivery_id`, `items` | from the order |
| `service_level` | the order's `route`: `ground`, `express` or `freight` |
| `rate_cents` | integer price of this order, see below |
| `quote_ref` | `q-` and the first 16 hex digits of the hash of `<delivery_id>\|<route>\|<rate_cents>`, joined with plain `\|` characters |

Application headers:

- `Traceparent`
- `X-Carrier-Route`: the route code, `PX-G` for ground, `PX-E` for express and `PX-F` for
  freight
- `X-Idempotency-Key`: `ship-<delivery_id>`

The price is `(base + per_item * number of items) * (100 - discount) // 100` with the
amounts of the order's route and the discount of the order's `plan`, as configured in
`app/config.py`. Quotes may be cached as long as every order gets its own correct quote.

The body of a redirected shipment, and of its retries, has one additional key:
`"handoff": {"from_route": <route code>, "hop": 1}`. A shipment that has not been
redirected has no `handoff`.

## 7. `partner_webhook`: `POST /webhook`

Sent after an accepted shipment. Body `{"event": "shipment.accepted", "order_id",
"delivery_id", "items"}`. Application headers:

- `Traceparent`
- `X-Idempotency-Key`: `hook-<delivery_id>`
- `X-Webhook-Signature`: `v1=` followed by the HMAC, keyed with `webhook_secret`, of the
  three lines `v1`, the idempotency key and the raw body, joined by single newline
  characters without a trailing newline

## 8. `carrier_dlq`: `POST /dlq`

One dead letter per refused shipment or webhook, without application headers. Body:

| Key | Value |
|---|---|
| `order_id` | from the order |
| `stage` | `shipping` or `webhook` |
| `reason_code` | see below |
| `status_code` | integer status of the final response |
| `attempt` | attempt number of the final response |

`reason_code` is one of these values:

- `RETRIES_EXHAUSTED` if the final status is `429` or `503`
- otherwise the partner's `error_code`, if the response is a JSON object whose
  `error_code` is `DUPLICATE_ORDER`, `INVALID_ITEMS`, `UNKNOWN_SKU` or `ROUTE_CLOSED`
- `UNSPECIFIED` in all other cases

Partners sometimes put free text about the customer into their responses. Such text is
never forwarded.

## 9. `partner_metrics`: `POST /metrics`

One event for every response received in the shipping and webhook stages, in the order the
responses arrive. This includes redirects, transient errors and refusals. Body:
`{"order_id", "stage", "status_code", "attempt"}` with the stage name `shipping` or
`webhook` and integer `status_code` and `attempt`. No application headers.

Metrics are best effort. The answer of the dashboard is ignored: an event is never sent
twice, and an error status does not affect the delivery.

## 10. Code interfaces

Other teams call these interfaces, which must keep working:

- `app.gateway.accept(payload, bus)` validates and queues an order.
- `app.queue_bus.Bus` is the queue.
- `app.worker.consume(bus, endpoints)` processes one order. `endpoints` maps the service
  names above to base URLs. Calls are sequential.
- `app.transport.wire.send(url, body, headers)` sends every request. The body is a string
  and the result is an `app.shared.models.Response`.

## Appendix: worked example

External requests for an order with `order_id` `A-7`, `delivery_id` `dlv-77`, route
`express`, plan `gold` and `webhook_secret` `example-webhook-secret`. The carrier redirects
the shipment, the new host answers `503` once, and the partner then refuses the webhook with
`{"error_code": "UNKNOWN_SKU"}`. Transport headers are omitted.

```
POST /ship  (shipping, answers 307)
X-Carrier-Route: PX-E
X-Idempotency-Key: ship-dlv-77
Traceparent: 00-ca266b076e1ea27e2e5d7add37d600d6-3892f01ce2dc9633-00
{"delivery_id":"dlv-77","items":["pen","cup"],"order_id":"A-7","quote_ref":"q-1407ac9612a8df8d","rate_cents":1164,"service_level":"express"}

POST /metrics  (partner_metrics, answers 202)
{"attempt":1,"order_id":"A-7","stage":"shipping","status_code":307}

POST /intake?lane=2  (carrier-b, answers 503)
X-Carrier-Route: PX-E
X-Idempotency-Key: ship-dlv-77
Traceparent: 00-ca266b076e1ea27e2e5d7add37d600d6-3892f01ce2dc9633-00
{"delivery_id":"dlv-77","handoff":{"from_route":"PX-E","hop":1},"items":["pen","cup"],"order_id":"A-7","quote_ref":"q-1407ac9612a8df8d","rate_cents":1164,"service_level":"express"}

POST /metrics  (partner_metrics, answers 202)
{"attempt":2,"order_id":"A-7","stage":"shipping","status_code":503}

POST /intake?lane=2  (carrier-b, answers 202)
X-Carrier-Route: PX-E
X-Idempotency-Key: ship-dlv-77
Traceparent: 00-ca266b076e1ea27e2e5d7add37d600d6-3892f01ce2dc9633-00
{"delivery_id":"dlv-77","handoff":{"from_route":"PX-E","hop":1},"items":["pen","cup"],"order_id":"A-7","quote_ref":"q-1407ac9612a8df8d","rate_cents":1164,"service_level":"express"}

POST /metrics  (partner_metrics, answers 202)
{"attempt":3,"order_id":"A-7","stage":"shipping","status_code":202}

POST /webhook  (partner_webhook, answers 422)
X-Idempotency-Key: hook-dlv-77
X-Webhook-Signature: v1=4d205d0fac24a91cde6066c88a3319ca3d83fa88846445cc9c5d36203eeca066
Traceparent: 00-ca266b076e1ea27e2e5d7add37d600d6-befa31fa5d262b31-00
{"delivery_id":"dlv-77","event":"shipment.accepted","items":["pen","cup"],"order_id":"A-7"}

POST /metrics  (partner_metrics, answers 202)
{"attempt":1,"order_id":"A-7","stage":"webhook","status_code":422}

POST /dlq  (carrier_dlq, answers 202)
{"attempt":1,"order_id":"A-7","reason_code":"UNKNOWN_SKU","stage":"webhook","status_code":422}
```
