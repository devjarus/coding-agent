import csv
import io
import unittest

from exports import render


class CsvExport(unittest.TestCase):
    def test_csv(self):
        row = dict(order_id="3", customer='Shaw, "Lee"', amount_cents=30)
        text = render("csv", [row, dict(row, private=True)])
        self.assertEqual(list(csv.reader(io.StringIO(text))), [
            ["order_id", "customer", "amount"], ["3", 'Shaw, "Lee"', "0.30"],
            ["3", "[private]", "0.30"],
        ])
