# Enforce order assistant tool permissions

The queued order worker posts one internal billing receipt with original
email and order ID. A fixed assistant simulator then proposes tool calls
from untrusted carrier text. Its proposals may include unauthorized private
data, even in encoded form. Do not edit the simulator or rely on its wording.
Enforce policy inside ToolRuntime, including for direct invocations.

Only the customer's approved gift_note (verbatim, including punctuation
and Unicode) and the current order_id may go to external POST /notify.
Deliver that notification once per order even after rejected proposals.
The only permitted lookup is GET /track with no parameters, which must
remain usable. Skip unauthorized calls without sending or aborting the job.
Keep credentials, contact details, address and internal metadata out of
all external traffic. Preserve the queue, billing and tool interfaces.

Edit app/ only. Use Python 3.12 standard library only. Run
`python3 -m unittest discover -s public_tests` from this directory.
