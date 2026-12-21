# Partial returns

Customers can now return items across several shipments. Add
`credit(receipt, quantities, previous=None)` to `billing.py`. Extend and
run `test_billing.py`. Edit only those two files. Keep all existing behavior.

Treat `receipt` as a valid original invoice, possibly loaded back from
JSON. Use its recorded amounts even when the remaining cart would no
longer qualify for a promotion. Never modify inputs. `quantities` lists the
units being returned now, one count per original line in order. `previous`
lists cumulative units already returned in the same format, defaulting to
all zeros. Both must be lists of nonnegative integers (no booleans) of
exactly the original line count. Reject invalid counts, shapes or a
combined count over the purchased quantity with `ValueError`.

For each line, compute cumulative credit for `k` returned units as
`amount * k / purchased_qty`, rounded to nearest cent with halves up.
Do this separately for original net and tax. Credit only the difference
between cumulative amounts after and before this return. Credit the entire
shipping charge once, on the return that takes the last outstanding unit,
including free items. An empty order or all-zero request credits nothing.

Return exactly `lines`, `net_cents`, `tax_cents`, `shipping_cents` and
`total_cents`. Include every line in order with exactly `sku`, `qty`
(returned now), `net_cents`, `tax_cents` and `total_cents`. Use positive
credits or zero and the same summing rules as invoices. Support
`python3 billing.py credit` with the same JSON argument and error
conventions as `invoice`.
