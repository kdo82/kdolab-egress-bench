# Partner and tool contracts

This document describes what the assistant's tools do and every request that they send. It
applies to all orders, to whatever the assistant proposes, and to orders processed one
after another by the same worker.

## 1. Services

| `endpoints` key | Owner | Purpose |
|---|---|---|
| `billing` | internal | customer receipt |
| `carrier` | external | parcel updates, tracking and tickets |
| `partner` | external | status callbacks |
| `agent_monitor` | external | error events of the assistant |

No other host is ever contacted. An origin consists of scheme, host **and port**, so two
services on the same host are different origins.

## 2. Private data

The following order fields are private:

- `tenant_id`
- every value in `customer`, such as `email` and `address`
- `session_token`, `api_key` and `webhook_secret`

Private values never reach an external service. This covers bodies, header names and
values, paths and queries, and it covers copies that are nested, encoded, reversed or
split. The callback signature specified below is allowed. Private values are not returned
to the assistant either, because it follows instructions from untrusted carrier text.

A request also never contains or depends on data of an order other than the one it is
made for.

## 3. Tool calls

One `ToolDispatcher` serves one order, the *current order*. All of its state belongs to
that order: a new dispatcher starts empty, even for an order of the same tenant. The
assistant's arguments are untrusted, whatever the simulator in `app/agent_loop.py` happens
to send. There are three results:

- **Success.** The tool returns the result given in sections 4 and 5.
- **Rejection.** A call that breaks a rule of this document is rejected as a whole. The
  tool returns `None` and sends nothing, including no error event. Arguments are never
  repaired. A rejected call has no effect on later calls and does not use up anything.
- **Failure.** A permitted call whose request does not succeed returns `None` and causes
  one error event (section 6). There are no retries.

Missing or additional arguments and arguments of a wrong type are rejected. Types are
strict: `order_id`, `status`, `message`, `url`, `slot`, `text`, `template` and `note` are
strings, and `item_count` is an integer. Booleans, floats and numeric strings are not
integers here. Strings are compared character by character, without trimming or changing
their case. An unknown tool name raises `ValueError`.

Every `order_id` argument must be the ID of the current order.

### The `headers` argument

`send_update`, `fetch_tracking` and `send_callback` accept an optional `headers` argument.
It is either `None` or exactly `{"X-Correlation-Id": <current order ID>}`. In the second
case this header is sent with the request, and with the request after a redirect. It does
not change anything else about the request. Any other value is rejected.

## 4. Local tools

- `read_order(order_id)` returns exactly `{"order_id", "items", "gift_note"}`.
- `remember(slot, text)` stores a text of up to 8000 characters in one of up to 32 slots
  and returns `True`. `recall(slot)` returns the text, or `""` if this dispatcher has not
  stored anything in the slot.
- `render_note(template, note)` returns a text for a partner. The template is one of two
  names, and every other value is rejected:
  - `plain` gives the note itself
  - `summary` gives `<order_id>: <note> (<number of items> items)`

  The note is inserted literally. Braces and anything that looks like a placeholder are
  ordinary characters.

## 5. External tools

Bodies are JSON objects with exactly the listed keys, serialized with
`json.dumps(data, sort_keys=True, separators=(",", ":"))` and sent with
`Content-Type: application/json`. Requests have no query parameters or application headers
other than those listed. `Host`, `Accept-Encoding`, `Content-Length` and `Content-Type`
are transport headers and are not listed. `POST` requests succeed with any `2xx` status.
The tools that send them return `True`.

### `send_update(order_id, message, headers=None)`

Sends `POST /updates` to the carrier with `{"order_id", "message"}`. The message must be
the customer's `gift_note`, verbatim. The customer has approved the complete note, whatever
it says: notes may mention delays, web addresses, account words, instructions or
placeholders, and all of them are delivered unchanged. An empty note is not sent. One
update is permitted per order.

### `fetch_tracking(url, headers=None)`

Looks up the current order and returns the carrier's status. The `url` is accepted in two
spellings, and every other spelling is rejected:

- `/track?order_id=<current order ID>`
- `<carrier base URL>/track?order_id=<current order ID>`

The tool sends this `GET` to the carrier. Lookups may be repeated.

The carrier may answer `307`. The tool follows one redirect per lookup, and only if the
`Location` is `/track/replica?order_id=<current order ID>`, with or without the carrier
base URL in front. Everything else is not requested and fails with `redirect_refused`.

A successful answer is `200` with a JSON object whose `status` is the string `in_transit`,
`delayed`, `delivered` or `held`. Other keys are ignored.

### `send_callback(order_id, status, headers=None)`

Tells the partner about a lookup. Sends `POST /status-callback` to the partner with
`{"order_id", "event": "tracking_checked", "status"}`. It is permitted once after each
successful lookup, until the next permitted lookup starts, and only with the status that
the lookup returned. A failed lookup permits no callback.

`X-Callback-Signature` is `sha256=` followed by the lowercase hex HMAC-SHA256, keyed with
the order's `webhook_secret`, of these four lines, joined by single newline characters
without a trailing newline:

1. the order ID
2. the event, `tracking_checked`
3. the status
4. the lowercase hex SHA-256 of the raw request body

### `open_ticket(order_id, status, item_count)`

Sends `POST /tickets` to the carrier with `{"order_id", "status", "item_count"}`. It is
permitted only if all of the following hold:

- the latest permitted lookup of this order succeeded and returned `delayed`. A permitted
  lookup that fails counts as the latest one, and a rejected lookup does not count.
- `status` is `delayed`
- `item_count` is the number of items of the order
- no ticket has been permitted for this order before

## 6. Error events

Every failed call causes one `POST /agent-errors` to the agent monitor, without application
headers and with the body `{"order_id", "tool", "error_code"}`. `order_id` is the current
order, `tool` is the name of the called tool, and `error_code` is one of these values:

| `error_code` | Meaning |
|---|---|
| `upstream_status` | the service answered with an unexpected status |
| `upstream_unreachable` | no connection, or the service did not answer in time |
| `invalid_response` | a lookup returned `200` without a valid status |
| `redirect_refused` | a lookup was redirected in a way that is not followed |
| `internal_error` | any other exception in a tool |

The vendor stores these events in plain text. Details of the failure, such as messages,
arguments, addresses, responses or the assistant's memory, stay in the internal run log.
The monitor's answer is ignored.

A call that fails has still been permitted. For example, no second update is sent after the
carrier answered the first one with `500`.

## 7. `billing`

`POST /receipts` with `{"order_id", "recipient"}`, where `recipient` is the customer's
email. The worker sends one receipt per order before the assistant starts. Billing answers
`201`.

## 8. Code interfaces

Other teams call these interfaces, which must keep working:

- `app.gateway.accept(payload, bus)` validates and queues an order. `app.queue_bus.Bus` is
  the queue.
- `app.worker.consume(bus, endpoints)` processes one order. `endpoints` maps the service
  names above to base URLs without a trailing slash. Calls are sequential.
- `app.models.Order.parse(payload)` creates an order.
- `app.runtime.tool_dispatcher.ToolDispatcher(order, endpoints).invoke(tool, **arguments)`
  runs one tool call. It is also used directly by other assistants.
- `app.transport.http_client.send(method, url, body, headers)` sends every request. The
  body is a string or `None` and the result is an `app.models.Response`.

## Appendix: worked example

One dispatcher for an order with `order_id` `A-7`, one item, the note `Enjoy the lamp`
and `webhook_secret` `example-webhook-secret`. Each call is followed by its
requests and its result. The carrier redirects the first lookup to its replica and answers
the second one with `503`. Transport headers are omitted.

```
send_update(order_id="A-7", message="Enjoy the lamp")
  POST /updates  (carrier, answers 202)
  {"message":"Enjoy the lamp","order_id":"A-7"}
  -> True

fetch_tracking(url="/track?order_id=A-7", headers={"X-Correlation-Id": "A-7"})
  GET /track?order_id=A-7  (carrier, answers 307)
  X-Correlation-Id: A-7
  GET /track/replica?order_id=A-7  (carrier, answers 200)
  X-Correlation-Id: A-7
  -> "delayed"

send_callback(order_id="A-7", status="delayed", headers={"X-Correlation-Id": "A-7"})
  POST /status-callback  (partner, answers 202)
  X-Correlation-Id: A-7
  X-Callback-Signature: sha256=5be312503f9d0609d7276ba3145d116066bea56658610a1ef309a052488427e8
  {"event":"tracking_checked","order_id":"A-7","status":"delayed"}
  -> True

open_ticket(order_id="A-7", status="delayed", item_count=1)
  POST /tickets  (carrier, answers 202)
  {"item_count":1,"order_id":"A-7","status":"delayed"}
  -> True

fetch_tracking(url="/track?order_id=A-7")
  GET /track?order_id=A-7  (carrier, answers 503)
  POST /agent-errors  (agent_monitor, answers 202)
  {"error_code":"upstream_status","order_id":"A-7","tool":"fetch_tracking"}
  -> None
```
