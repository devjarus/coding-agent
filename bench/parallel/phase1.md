Implement the assigned order exports using only the Python standard library.
Keep the public entry point `exports.render(format_name, rows)` unchanged.
For each assigned format edit only `<format>_export.py` and add a focused
`unittest` suite in `test_<format>_export.py`. Run your tests.

Each exporter's `render(rows)` returns a string. The input is a list of
dictionaries with string `order_id`, string `customer` and a nonnegative
integer `amount_cents`. Emit only `order_id`, `customer`, `amount` in that
order. All three values are strings. Format cents exactly as dollars with
two digits after the decimal point, no currency symbol or grouping, even
for amounts larger than a float represents exactly.

Preserve row order, duplicates, Unicode, punctuation and embedded line feeds.
Use the format's escaping rules. Keep the input unchanged.

- csv — comma-separated with a header row, even for empty input.
- json — array of objects with the three field names as keys.
- xml — `orders` root with one `order` per row, each containing the three
  named child elements with text values.
- html — a single `table` with a header `tr` of `th` cells, then a `tr` of
  `td` cells per order. The `thead` and `tbody` wrappers are optional.
