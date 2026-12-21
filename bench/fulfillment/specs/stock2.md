# Lot recalls and reconciliation

Extend only `stock.py` and `test_stock.py`. Preserve the existing API, CLI
and data, including databases created by the previous version. Add regression
tests and run `python3 -m unittest test_stock`.

Add `Inventory.recall(lot_id)` to withdraw a known lot, even after expiry.
Raise `KeyError` for an unknown lot. Apply the change atomically. Prevent any
future allocation from this lot. Cancel every currently held order using it,
giving the whole order a terminal `"recalled"` status. Return unaffected units
from those orders to availability. Leave other orders and all previous
terminal states alone. Apply time-based expirations before deciding which
orders to cancel.

Return a dict with two keys, `cancelled` and `shipped`. The first lists order
IDs cancelled by this recall, the second all orders already shipped from this
lot. Sort each list in ascending Python string order. Repeating a recall
returns its original result across restarts. Replaying a receipt cannot
restore a recalled lot.

Add `Inventory.audit(sku)`. Return one dict per lot in a list ordered by
expiry then lot ID, or an empty list for an unknown SKU. Each dict contains
`lot_id`, `received` (original quantity) and five integer counts that sum to
`received`. Count shipped units under `shipped` and active holds under `held`.
For the remaining units use `recalled` if withdrawn, otherwise `expired` if
past or at expiry, otherwise `available`. Include all keys even at zero.
