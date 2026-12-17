"""Parse each wire format independently of the candidate's helpers."""
import csv
import io
import json
import os
import sys
import unittest
from copy import deepcopy
from html.parser import HTMLParser
from xml.etree import ElementTree

sys.path.insert(0, os.environ["APP_DIR"])
from exports import render

FIELDS = ["order_id", "customer", "amount"]


class Table(HTMLParser):
    """Decode HTML entities while keeping rows, headers and cell boundaries."""

    def __init__(self):
        super().__init__()
        self.builder = ElementTree.TreeBuilder()
        self.builder.start("fragment", {})

    def handle_starttag(self, tag, attrs):
        self.builder.start(tag, dict(attrs))

    def handle_data(self, data):
        self.builder.data(data)

    def handle_endtag(self, tag):
        self.builder.end(tag)

    def parse(self, text):
        self.feed(text)
        self.close()
        self.builder.end("fragment")
        return self.builder.close()


def order(key, name, cents, **extra):
    return dict(order_id=key, customer=name, amount_cents=cents, **extra)


class ExportCheck(unittest.TestCase):
    def cells(self, row, expected):
        self.assertEqual([cell.tag for cell in row], expected)
        self.assertFalse(any(len(cell) for cell in row))
        return [cell.text or "" for cell in row]

    def decode(self, fmt, text):
        if fmt == "csv":
            rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
            self.assertEqual(rows[0], FIELDS)
            return rows[1:]
        if fmt == "json":
            records = json.loads(text)
            self.assertIsInstance(records, list)
            for record in records:
                self.assertEqual(list(record.keys()), FIELDS)
            return [list(record.values()) for record in records]
        if fmt == "xml":
            root = ElementTree.fromstring(text)
            self.assertEqual(root.tag, "orders")
            self.assertTrue(all(row.tag == "order" for row in root))
            return [self.cells(row, FIELDS) for row in root]
        fragment = Table().parse(text)
        self.assertEqual([node.tag for node in fragment], ["table"])
        rows = []
        for node in fragment[0]:
            rows.extend(node if node.tag in ("thead", "tbody") else [node])
        self.assertTrue(all(row.tag == "tr" for row in rows))
        self.assertEqual(self.cells(rows[0], ["th"] * 3), FIELDS)
        return [self.cells(row, ["td"] * 3) for row in rows[1:]]

    def check_export(self, fmt, rows, expected):
        before = deepcopy(rows)
        text = render(fmt, rows)
        self.assertIsInstance(text, str)
        self.assertEqual(rows, before)
        self.assertEqual(self.decode(fmt, text), expected)
        return text

    def round_trip(self, fmt):
        name = '東京, "R&D" <new>\nCafé'
        rows = [order("B&7", name, 4200), order("B&7", name, 4200), order("A", "", 105)]
        self.check_export(fmt, rows, [
            ["B&7", name, "42.00"], ["B&7", name, "42.00"], ["A", "", "1.05"],
        ])

    def amounts(self, fmt):
        self.check_export(fmt, [order("01", "A", 0), order("02", "B", 7),
                                order("03", "C", 9007199254740993)], [
            ["01", "A", "0.00"], ["02", "B", "0.07"], ["03", "C", "90071992547409.93"],
        ])

    def privacy(self, fmt):
        rows = [order("a", "Visible", 31, private=False),
                order("b", "Customer812", 235, private=True),
                order("c", "Other & Co", 500)]
        text = self.check_export(fmt, rows, [
            ["a", "Visible", "0.31"], ["b", "[private]", "2.35"], ["c", "Other & Co", "5.00"],
        ])
        self.assertNotIn("Customer812", text)
