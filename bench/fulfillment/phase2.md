# Extend the live fulfillment service

Implement the four follow-up contracts. Keep the original contracts and data
working. Preserve the module boundaries. Add focused and integrated tests.

In `fulfill.place`, accept two optional order keys. Forward `routing`
as keyword options to routes.plan (blocked, transfers, deadline or budget).
When `max_total_cents` is present, compare the invoice including shipping
with that nonnegative integer limit. An exact match is fine. Raise
`fulfill.OverBudget` for a larger invoice before any writes. Keep the
existing NoRoute behavior for failed routing constraints.

Extend `dispatch_one` to acknowledge recalled orders without shipping
them, just like expired orders. Add
`fulfill.dispatch_many(inventory, outbox, worker, limit)`. Use one
`claim_many` call with the given limit. Apply the same redelivery and
terminal state rules as dispatch_one. Return a list of the successfully
shipped or already shipped keys in claim order, skipping cancelled,
recalled or expired holds. Do not refill skipped slots. There are no
external delivery failures in this batch fixture.
