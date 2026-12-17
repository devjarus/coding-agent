# Build a fulfillment service

One Python 3.9 standard-library project. Implement all four independent
component contracts supplied alongside this brief, each in its assigned
root module and matching unittest file. Components must work on their own.
The lead owns only the integration module `fulfill.py` and `test_fulfill.py`
during parallel work, and may repair the combined result after workers finish.

## Order flow

Expose `fulfill.place(inventory, outbox, order)` using the real component
APIs with dependency injection. Use separate stock and outbox database files.
The caller supplies the two instances. No module should import another
component except in this integration layer or its tests.

The order dict has keys `id`, `lines`, `legs`, `origin`, `destination`,
`ready_at`, `weight`. Lines are a nonempty list of dicts with keys `sku`,
`qty`, `unit_cents`. Other inputs follow the component contracts.

1. Use routes.plan for the shipment. Raise `fulfill.NoRoute` if unavailable.
2. Use billing.invoice with the freight cost as shipping_cents. Its default
   settings charge no other fees. Do both computations before any write.
3. Sum duplicate SKUs for inventory.reserve using the order ID. Propagate
   stock.Shortage without enqueueing. Preserve the original lines for billing.
4. Publish one message with outbox.put using the order ID as key and the
   following receipt as payload. Return the same receipt. Include exactly
   `id`, `lots` (the allocation), `route` (full plan) and `total_cents`.
   If publication raises before writing, release the new reservation and
   propagate the error. A released ID cannot be reused for a new order.

Assume globally unique IDs except identical retries of successful calls,
no simultaneous placement of the same ID and no process crash mid-call.
An identical retry while held must give the same receipt, with one message
and one hold. Never mutate the caller's input.

`fulfill.dispatch_one(inventory, outbox, worker)` claims one message.
Return None if empty. For an active reservation, ship it, acknowledge the
message and return its key. A redelivery after shipping should simply
acknowledge and return the key. For an expired or released order acknowledge
and return None. Include tests with real components and a failed publisher.
