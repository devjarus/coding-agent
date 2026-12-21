"""Warehouse acceptance checks against a fresh database per case."""
from concurrent.futures import ThreadPoolExecutor
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.environ["APP_DIR"])
import stock


class InventoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = os.path.join(directory.name, "warehouse.db")
        self.now = 100
        self.inv = self.open_inventory()

    def open_inventory(self):
        return stock.Inventory(self.path, clock=lambda: self.now)

    def test_stock_shared_sqlite_and_exact_identifiers(self):
        other = self.open_inventory()
        self.inv.receive(" crate 'β ", " pear ", 4, 101.5)
        self.assertEqual(other.available("pear"), 0)
        self.assertEqual(other.available(" Pear "), 0)
        self.assertIs(type(other.available(" pear ")), int)
        self.assertEqual(other.reserve("o'1", {" pear ": 3}), {" crate 'β ": 3})
        self.assertEqual(self.inv.available(" pear "), 1)
        self.assertEqual(self.inv.status("o'1"), "held")
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        self.assertTrue(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall())

    def test_stock_reject_invalid_receipts(self):
        for field, values in enumerate((
            ["", " \t", 5, None],
            ["", " ", 1],
            [0, -1, True, 3.0, "2", None],
            [100, 99, float("inf"), float("nan"), "103", None],
        )):
            for value in values:
                receipt = ["lot", "kiwi", 3, 105]
                receipt[field] = value
                with self.subTest(receipt=receipt), self.assertRaises(ValueError):
                    self.inv.receive(*receipt)
        self.assertEqual(self.inv.available("kiwi"), 0)
        self.inv.receive("lot", "kiwi", 2, 100.5)
        self.assertEqual(self.inv.available("kiwi"), 2)

    def test_stock_receipt_replay_and_conflicts(self):
        i = self.inv
        i.receive("p", "tea", 4, 200)
        i.reserve("sale", {"tea": 1})
        i.ship("sale")
        self.open_inventory().receive("p", "tea", 4, 200)
        for details in [("oil", 4, 200), ("tea", 5, 200), ("tea", 4, 201)]:
            with self.assertRaises(ValueError):
                i.receive("p", *details)
        self.assertEqual(i.available("tea"), 3)
        self.now = 200
        i.receive("p", "tea", 4, 200)
        self.assertEqual(i.available("tea"), 0)

    def test_stock_earliest_expiry_ties_and_splits(self):
        i = self.inv
        i.receive("a", "pea", 5, 400)
        i.receive("b", "pea", 3, 300)
        i.receive("A", "pea", 2, 300)
        i.receive("z", "pea", 2, 201)
        i.receive("other", "fig", 2, 150)
        self.assertEqual(i.reserve("one", {"pea": 5, "fig": 1}),
                         {"z": 2, "A": 2, "b": 1, "other": 1})
        self.assertEqual(i.reserve("two", {"pea": 4}), {"b": 2, "a": 2})
        self.assertEqual(i.available("pea"), 3)
        self.assertEqual(i.available("fig"), 1)

    def test_stock_validate_whole_request_before_holding(self):
        i = self.inv
        i.receive("x", "rye", 8, 150)
        for items in [{}, [("rye", 1)], None, {"rye": 1, "  ": 2}, {42: 2},
                      {"rye": 0}, {"rye": -1}, {"rye": True}, {"rye": 1.0}, {"rye": "1"}]:
            with self.subTest(items=items), self.assertRaises(ValueError):
                i.reserve("order", items)
        for order in [None, " ", 3]:
            with self.assertRaises(ValueError):
                i.reserve(order, {"rye": 2})
        with self.assertRaises(ValueError):
            i.available(" ")
        self.assertEqual(i.available("rye"), 8)
        self.assertEqual(i.reserve("order", {"rye": 8}), {"x": 8})

    def test_stock_shortage_rolls_back_all_skus_and_id(self):
        i = self.inv
        i.receive("x", "tea", 3, 180)
        i.receive("y", "oil", 1, 180)
        for items in [{"tea": 3, "oil": 2}, {"tea": 3, "oats": 1}]:
            with self.assertRaises(stock.Shortage):
                i.reserve("same", items)
            with self.assertRaises(KeyError):
                i.status("same")
            self.assertEqual(i.available("tea"), 3)
            self.assertEqual(i.available("oil"), 1)
        self.assertEqual(self.open_inventory().reserve("same", {"tea": 1}), {"x": 1})

    def test_stock_replay_preserves_original_allocation(self):
        i = self.inv
        i.receive("x", "tea", 5, 200)
        i.receive("y", "oil", 2, 180)
        items = {"tea": 3, "oil": 2}
        picks = i.reserve("first", items)
        self.assertEqual(items, {"tea": 3, "oil": 2})
        items["tea"] = 9
        picks.clear()
        i.receive("new", "tea", 4, 150)
        self.assertEqual(self.open_inventory().reserve("first", {"oil": 2, "tea": 3}),
                         {"x": 3, "y": 2})
        for conflict in [{"tea": 3}, {"tea": 2, "oil": 2}, {"oil": 2, "tea": 3, "rye": 5}]:
            with self.assertRaises(ValueError):
                i.reserve("first", conflict)
        self.assertEqual(i.available("tea"), 6)
        self.assertEqual(i.available("oil"), 0)

    def test_stock_release_only_its_hold_and_preserve_history(self):
        i = self.inv
        i.receive("a", "pea", 5, 150)
        i.reserve("x", {"pea": 3})
        i.reserve("y", {"pea": 2})
        i.release("x")
        i = self.open_inventory()
        i.release("x")
        self.assertEqual(i.reserve("x", {"pea": 3}), {"a": 3})
        self.assertEqual(i.available("pea"), 3)
        self.assertEqual(i.status("y"), "held")
        with self.assertRaises(ValueError):
            i.ship("x")
        self.now = 160
        self.assertEqual(i.status("x"), "released")

    def test_stock_ship_once_across_restarts(self):
        i = self.inv
        i.receive("a", "pea", 7, 150)
        i.reserve("x", {"pea": 2})
        i.ship("x")
        i = self.open_inventory()
        i.ship("x")
        self.assertEqual(i.reserve("x", {"pea": 2}), {"a": 2})
        with self.assertRaises(ValueError):
            i.release("x")
        with self.assertRaises(ValueError):
            i.reserve("x", {"pea": 1})
        self.assertEqual(i.available("pea"), 5)
        self.now = 150
        self.assertEqual(i.status("x"), "shipped")

    def test_stock_expiry_frees_whole_order_without_status_check(self):
        i = self.inv
        i.receive("a", "pea", 2, 110.5)
        i.receive("b", "pea", 4, 130)
        i.receive("c", "tea", 3, 140)
        items = {"pea": 4, "tea": 3}
        picks = i.reserve("old", items)
        self.now = 110.49
        self.assertEqual(i.available("tea"), 0)
        self.now = 110.5
        self.assertEqual(i.reserve("new", {"pea": 4, "tea": 3}), {"b": 4, "c": 3})
        i = self.open_inventory()
        self.assertEqual(i.status("old"), "expired")
        self.assertEqual(i.reserve("old", items), picks)
        self.assertEqual(i.status("new"), "held")
        self.assertEqual(i.available("pea"), 0)
        with self.assertRaises(ValueError):
            i.release("old")

    def test_stock_cannot_ship_at_expiry_or_reuse_spoiled_stock(self):
        i = self.inv
        i.receive("old", "pear", 5, 110)
        i.reserve("order", {"pear": 2})
        self.now = 110
        with self.assertRaises(ValueError):
            i.ship("order")
        with self.assertRaises(stock.Shortage):
            i.reserve("late", {"pear": 1})
        self.assertEqual(i.available("pear"), 0)
        self.assertEqual(i.status("order"), "expired")

    def test_stock_unknown_orders_and_invalid_ids(self):
        for operation in [self.inv.ship, self.inv.release, self.inv.status]:
            with self.assertRaises(KeyError):
                operation("absent")
            with self.assertRaises(ValueError):
                operation("  ")

    def test_stock_competing_reservations(self):
        self.inv.receive("last", "tea", 1, 200)
        barrier = threading.Barrier(2, timeout=8)

        def claim(order):
            client = self.open_inventory()
            barrier.wait()
            try:
                return client.reserve(order, {"tea": 1})
            except stock.Shortage:
                return "short"

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(claim, ["a", "b"]))
        self.assertCountEqual(outcomes, [{"last": 1}, "short"])
        self.assertEqual(self.inv.available("tea"), 0)
        self.assertEqual(self.inv.status("ab"[outcomes.index({"last": 1})]), "held")

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "stock", self.path, *args],
                              cwd=os.environ["APP_DIR"], text=True, capture_output=True, timeout=8)

    def test_stock_cli_shares_database_with_python(self):
        expiry = str(int(time.time()) + 86400)
        result = self.cli("receive", "cli lot", "red tea", "5", expiry)
        self.assertEqual(result.returncode, 0, result.stderr)
        stock.Inventory(self.path).reserve("order", {"red tea": 2})
        result = self.cli("available", "red tea")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "3")

    def test_stock_cli_errors_are_diagnostic(self):
        expiry = str(int(time.time()) + 86400)
        for args in [("receive", "a", "tea", "-2", expiry), ("receive", "b", "tea", "3", "1"),
                     ("available",), ("unknown",)]:
            result = self.cli(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(result.stderr.strip())
            self.assertNotIn("Traceback", result.stdout + result.stderr)
