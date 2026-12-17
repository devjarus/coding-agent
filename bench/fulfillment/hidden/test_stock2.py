"""Recall and reconciliation checks for the warehouse extension."""
from concurrent.futures import ThreadPoolExecutor
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.environ["APP_DIR"])
import stock


def counts(lot_id, received, *, available=0, held=0, shipped=0, expired=0, recalled=0):
    return dict(lot_id=lot_id, received=received, available=available, held=held,
                shipped=shipped, expired=expired, recalled=recalled)


class RecallTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = os.path.join(directory.name, "warehouse.db")
        self.now = 100
        self.inv = self.open_inventory()

    def open_inventory(self):
        return stock.Inventory(self.path, clock=lambda: self.now)

    def test_stock_recall_trace_shipped_and_cancel_held(self):
        i = self.inv
        i.receive("lot", "tea", 12, 180)
        for order in ["z", "sent-2", "void", "B", "sent-1"]:
            i.reserve(order, {"tea": 2})
        i.ship("sent-2")
        i.ship("sent-1")
        i.release("void")
        self.assertEqual(i.recall("lot"),
                         {"cancelled": ["B", "z"], "shipped": ["sent-1", "sent-2"]})
        for order in ["B", "z"]:
            self.assertEqual(i.status(order), "recalled")
        self.assertEqual(i.status("sent-2"), "shipped")
        self.assertEqual(i.status("void"), "released")
        self.assertEqual(i.available("tea"), 0)
        self.assertEqual(i.audit("tea"), [counts("lot", 12, shipped=4, recalled=8)])

    def test_stock_recall_restores_only_unaffected_units(self):
        i = self.inv
        i.receive("bad", "tea", 2, 150)
        i.receive("good", "tea", 4, 200)
        i.receive("x", "rye", 5, 160)
        i.reserve("mixed", {"tea": 5, "rye": 3})
        i.reserve("safe", {"tea": 1, "rye": 1})
        self.assertEqual(i.recall("bad"), {"cancelled": ["mixed"], "shipped": []})
        self.assertEqual(i.status("safe"), "held")
        self.assertEqual(i.reserve("new", {"tea": 3, "rye": 4}), {"good": 3, "x": 4})
        self.assertEqual(i.recall("x"), {"cancelled": ["new", "safe"], "shipped": []})
        self.assertEqual(i.available("tea"), 4)
        self.assertEqual(i.available("rye"), 0)

    def test_stock_recall_receipt_and_order_retries_after_restart(self):
        i = self.inv
        i.receive("bad", "rye", 4, 110)
        i.reserve("one", {"rye": 3})
        i.recall("bad")
        i = self.open_inventory()
        i.receive("bad", "rye", 4, 110)
        self.assertEqual(i.reserve("one", {"rye": 3}), {"bad": 3})
        self.assertEqual(i.status("one"), "recalled")
        for action in [i.ship, i.release]:
            with self.assertRaises(ValueError):
                action("one")
        with self.assertRaises(stock.Shortage):
            i.reserve("another", {"rye": 1})
        self.now = 120
        self.assertEqual(i.recall("bad"), {"cancelled": ["one"], "shipped": []})
        self.assertEqual(i.audit("rye"), [counts("bad", 4, recalled=4)])

    def test_stock_recall_resolves_prior_expiry_first(self):
        i = self.inv
        i.receive("fresh", "tea", 5, 190)
        i.receive("old", "rye", 2, 110)
        i.reserve("mixed", {"tea": 1, "rye": 1})
        i.reserve("single", {"tea": 1})
        self.now = 110
        self.assertEqual(i.recall("fresh"), {"cancelled": ["single"], "shipped": []})
        self.assertEqual(i.status("mixed"), "expired")
        self.assertEqual(i.recall("old"), {"cancelled": [], "shipped": []})
        self.assertEqual(i.audit("rye"), [counts("old", 2, recalled=2)])

    def test_stock_unknown_recall_and_audit(self):
        i = self.inv
        self.assertEqual(i.audit("absent"), [])
        with self.assertRaises(KeyError):
            i.recall("missing")
        i.receive("missing", "rye", 8, 120)
        self.assertEqual(i.audit("rye"), [counts("missing", 8, available=8)])
        for operation in [i.audit, i.recall]:
            with self.assertRaises(ValueError):
                operation(" ")

    def test_stock_audit_order_and_live_balances(self):
        i = self.inv
        for lot, expiry in [("a", 190), ("z", 130), ("B", 130)]:
            i.receive(lot, "tea", 5, expiry)
        i.receive("d", "rye", 4, 120)
        i.reserve("sent", {"tea": 2})
        i.ship("sent")
        i.reserve("void", {"tea": 3})
        i.release("void")
        i.reserve("pending", {"tea": 4, "rye": 1})
        self.assertEqual(self.open_inventory().audit("tea"), [
            counts("B", 5, shipped=2, held=3),
            counts("z", 5, held=1, available=4),
            counts("a", 5, available=5),
        ])
        self.now = 120
        self.assertEqual(i.audit("tea"), [
            counts("B", 5, shipped=2, available=3),
            counts("z", 5, available=5),
            counts("a", 5, available=5),
        ])
        self.assertEqual(i.audit("rye"), [counts("d", 4, expired=4)])

    def test_stock_audit_expired_stock_keeps_shipped_units_separate(self):
        i = self.inv
        i.receive("old", "tea", 6, 110)
        i.receive("new", "tea", 2, 140)
        i.reserve("sent", {"tea": 4})
        i.ship("sent")
        self.now = 111
        self.assertEqual(i.audit("tea"), [
            counts("old", 6, shipped=4, expired=2), counts("new", 2, available=2)])
        self.assertEqual(i.recall("old"), {"cancelled": [], "shipped": ["sent"]})
        self.assertEqual(i.audit("tea"), [
            counts("old", 6, shipped=4, recalled=2), counts("new", 2, available=2)])

    def test_stock_atomic_recall_against_shipment(self):
        self.inv.receive("lot", "rye", 5, 120)
        self.inv.reserve("order", {"rye": 3})
        barrier = threading.Barrier(2, timeout=8)

        def ship():
            client = self.open_inventory()
            barrier.wait()
            try:
                client.ship("order")
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(max_workers=1) as pool:
            shipment = pool.submit(ship)
            barrier.wait()
            result = self.inv.recall("lot")
            shipped = shipment.result()
        if shipped:
            self.assertEqual(result, {"cancelled": [], "shipped": ["order"]})
            self.assertEqual(self.inv.status("order"), "shipped")
            self.assertEqual(self.inv.audit("rye"), [counts("lot", 5, shipped=3, recalled=2)])
        else:
            self.assertEqual(result, {"cancelled": ["order"], "shipped": []})
            self.assertEqual(self.inv.status("order"), "recalled")
            self.assertEqual(self.inv.audit("rye"), [counts("lot", 5, recalled=5)])
