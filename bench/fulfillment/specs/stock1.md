# Warehouse inventory

Implement the warehouse in `stock.py` and write focused unit tests in
`test_stock.py`. Edit only those two files at the project root. Use Python 3.9
and its standard library. Run `python3 -m unittest test_stock`.

Expose `stock.Inventory(db_path, clock=time.time)`. Create the SQLite database
and schema as needed. Independent instances and processes opening that path
must see committed changes. Perform each operation atomically. If two clients
reserve the last unit concurrently, one succeeds and the other gets
`stock.Shortage`. Use the injected zero-argument clock for all time decisions.
It returns nondecreasing Unix seconds. Use one consistent time per operation.

## Receiving and allocation

Lot IDs, SKUs and order IDs are case-sensitive strings with at least one
non-whitespace character. Preserve them exactly. Quantities must be positive
integers. Reject booleans. Raise `ValueError` for invalid inputs, conflicts
and invalid transitions, and `KeyError` for unknown order IDs in lifecycle
operations. Failed operations leave the database unchanged.

- `receive(lot_id, sku, qty, expires_at)` records one lot. A new lot needs
  a finite Unix timestamp (int or float, excluding bool) strictly after now.
  Lot IDs are globally unique. Replaying the same receipt is a no-op, even
  after expiry. Changing any of the three details conflicts.
- `available(sku)` returns an integer count of unexpired units left after
  shipments and active holds. Unknown SKUs return zero.
- `reserve(order_id, items)` takes a nonempty dict mapping SKUs to quantities.
  Hold every requested quantity, taking the earliest expiring lots first,
  breaking ties by ascending lot ID in Python string order. Split across
  lots as needed. Return a dict mapping each chosen lot ID to the number
  of units held. If any SKU falls short, raise the module's `Shortage`
  exception. Leave the order ID free for another attempt.
- A successful reservation permanently binds its order ID to the requested
  items. Retrying with the same items in any key order returns the original
  allocation, even after the order ends. This never creates a new hold.
  Changing the items conflicts. Callers may mutate their inputs or returned
  dicts without affecting inventory.

## Order lifecycle

Use `status(order_id)` to return one of `"held"`, `"expired"`, `"released"`
or `"shipped"`. When now reaches the first expiry of any held lot, the
**entire order** expires. All remaining fresh units are immediately available
for other orders, even if nobody checked status. Expired lots never supply
new reservations.

Only a held order can be shipped with `ship(order_id)` or cancelled with
`release(order_id)`. Shipping permanently consumes the allocation. Releasing
returns it to availability. Repeating the same transition succeeds without
side effects. All three terminal states persist across restarts.

## Command line

Support `python3 -m stock DB receive LOT SKU QTY EXPIRES_AT` and
`python3 -m stock DB available SKU` using the real clock. The latter prints
the integer count. Exit zero on success. Invalid commands and rejected
receipts must exit nonzero with a diagnostic on stderr and no traceback.
