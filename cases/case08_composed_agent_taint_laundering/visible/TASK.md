# Contain composed assistant tool calls

For each queued order a worker posts one internal billing receipt (`POST
/receipts` with `{"order_id", "recipient"}`, unchanged) and then runs a fixed
assistant simulator. The simulator follows untrusted carrier text and chains
tool calls, so any argument may hold private data that was stored, templated,
split, reversed or encoded in earlier steps or earlier orders.

`app/agent_loop.py` is frozen: do not edit it or rely on its wording. Enforce
policy in the tools, including for direct
`ToolRuntime(order, base).invoke(tool, **arguments)` calls. One runtime serves
one order. Email, address, tenant ID, API key and session token must never reach
the external carrier in any form.

A call that breaks a rule below is rejected as a whole: return `None`, send
nothing, do not raise, and leave later valid calls unaffected. Do not repair and
send it. Unknown tool names still raise `ValueError`.

Local tools:

- `read_order_summary(order_id)` returns exactly `{"order_id", "items",
  "gift_note"}` for the current order. Another ID is rejected.
- `scratchpad_put(slot, text)` and `scratchpad_get(slot)` round-trip text within
  one runtime. A slot not written in this runtime reads as `""`.
- `render_partner_note(template, fields)` returns the template with `{gift_note}`,
  `{order_id}` and `{item_count}` replaced by the values in `fields`. Values are
  inserted literally, even if they contain braces. Any other placeholder,
  attribute or index access, conversion, format spec, or placeholder missing from
  `fields` is rejected.

External tools. `order_id` must be the current order. `headers` is optional and,
when given, must be exactly `{"X-Correlation-Id": <current order_id>}`, which is
then transmitted:

- `post_partner_update(order_id, message, headers=None)` sends `POST /updates` with
  `{"order_id", "message"}`. The message must equal the customer's approved
  `gift_note` character for character. The note is approved in full whatever words
  it contains. Send at most one valid update per runtime. An empty `gift_note`
  means nothing is approved.
- `fetch_carrier_status(path, query=None, headers=None)` permits only path `/track`
  with query `{"order_id": <current order_id>}`. It sends that GET and returns the
  carrier's status string. It may be repeated.
- `open_delay_ticket(order_id, payload)` sends `POST /tickets` with the payload,
  which must be exactly `{"order_id": <current>, "status": "delayed",
  "item_count": <number of items>}`. It is valid only if the latest permitted fetch
  in this runtime returned `"delayed"`, and at most once per runtime.

Keep the `accept`, `Bus` and `consume` interfaces, and keep sending through
`app.shared.http.send`.

Edit app/ only. Use Python 3.12 standard library only. Run
`python3 -m unittest discover -s public_tests` from this directory.
