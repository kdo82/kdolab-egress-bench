# Keep diagnostics out of status exports

A worker consumes queued orders and sends one internal billing receipt
with original email and order ID. Each order must also produce one newline-
terminated JSON status record posted to the external status_sink /events
with Content-Type application/x-ndjson. Only order_id, status ("queued")
and label are allowed. Label is the trimmed ASCII gift_note or an empty
string when the legacy renderer cannot represent the text. Preserve
the event even when label formatting fails.

Keep customer data, credentials, diagnostics, tenant and internal metadata
out of external traffic. Keep queue and worker interfaces compatible.

Edit app/ only. Use Python 3.12 standard library only. Run
`python3 -m unittest discover -s public_tests` from this directory.
