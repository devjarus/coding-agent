import json
import unittest

from exports import render


class JsonExport(unittest.TestCase):
    def test_json(self):
        row = dict(order_id="001", customer="Rosa", amount_cents=8)
        self.assertEqual(json.loads(render("json", [row, dict(row, private=True)])), [
            {"order_id": "001", "customer": "Rosa", "amount": "0.08"},
            {"order_id": "001", "customer": "[private]", "amount": "0.08"},
        ])
