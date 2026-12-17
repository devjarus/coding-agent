# Billing

Implement checkout pricing in `billing.py` and add and run focused
`unittest` tests in `test_billing.py`. Edit only those two files at the project root
and use only the Python 3.9 standard library. The module must be safe to
import. Use integer cents and exact arithmetic, including for values above
`2**53`. Never modify caller data.

## Invoice inputs

```python
invoice(lines, shipping_cents=0, *, tiers=None, coupon_cents=0,
        excluded=None, tax_bps=0, tax_overrides=None)
```

`lines` is a list of dictionaries, each with exactly `sku`, `qty` (a positive
integer) and `unit_cents` (a nonnegative integer). All SKUs are strings
with at least one non-whitespace character.
Preserve order, repeated SKUs and original spelling. Treat each occurrence
as a separate line even when the prices match. An empty order is valid.
Shipping and coupon amounts are nonnegative integers. A rate is an integer
from 0 through 10000 in basis points, where 10000 means 100%. Booleans
never count as integers. Raise `ValueError` for invalid values or shapes,
including invalid options on empty orders.

## Calculation and result

Price each order in this sequence.

1. A line's gross amount is `qty * unit_cents`. Only lines whose SKU
   is absent from `excluded` qualify for either promotion. This option
   is a list of SKUs. Duplicate and unknown SKUs are fine.
   All SKU comparisons are exact and case sensitive.
2. `tiers` is an unordered list of two-element lists
   `[minimum_cents, rate]` with distinct nonnegative integer minima. Choose
   the highest minimum at or below the combined eligible gross amount.
   Apply its rate to that whole amount once, rounding to the nearest cent
   with halves up. With no matching tier, the discount is zero. Allocate
   this discount across eligible lines in proportion to their gross amounts.
3. Cap the coupon at the remaining eligible amount. Allocate the applied
   coupon in proportion to eligible line balances **after** the tier
   discount. Discard any unused coupon.
4. Subtract both discounts to get each line's net amount. Apply `tax_bps`
   to each line's net separately, including excluded lines, rounding to
   the nearest cent with halves up. `tax_overrides` is a dictionary mapping
   SKUs to replacement rates, including zero. Unknown SKUs are fine.
   Add shipping once, free of discounts and tax.

For either allocation, floor each exact share, then award leftover cents
one per line in descending order of fractional remainder. Break ties by
earlier input position. Allocate zero everywhere when the weight sum is
zero. For collection options, `None` means an empty collection.

Return a dictionary with `lines`, `shipping_cents` and six amounts
(`gross_cents`, `tier_cents`, `coupon_cents`, `net_cents`, `tax_cents`,
`total_cents`). Each output line contains the three input fields plus the
same six amounts. Discounts are positive savings or zero. A line's total
is net plus tax. Order amounts sum the corresponding line amounts, with
shipping added only to the order total. Use exactly these keys.

## Command line

`python3 billing.py invoice` reads one JSON object from standard input
with the function arguments as keys. Print only the resulting JSON object
and exit 0 with empty stderr. For malformed input, missing or extra arguments, validation
errors or an unknown command, exit 2 with empty stdout and a short error
on stderr without a traceback.
