"""Live routing constraints, order ceilings and delivery batches."""
import os
import sys
import tempfile
import unittest
from copy import deepcopy

sys.path.insert(0, os.environ["APP_DIR"])
import fulfill
import outbox
import stock


def request(key, sku="unit", **options):
    legs = [
        dict(id="fast", origin="A", destination="B", depart=0, arrive=10, cost=12, capacity=1),
        dict(id="slow", origin="A", destination="B", depart=0, arrive=30, cost=5, capacity=1),
        dict(id="in", origin="A", destination="H", depart=0, arrive=5, cost=2, capacity=1),
        dict(id="out", origin="H", destination="B", depart=8, arrive=15, cost=1, capacity=1),
    ]
    return dict(id=key, lines=[dict(sku=sku, qty=1, unit_cents=100)], legs=legs,
                origin="A", destination="B", ready_at=0, weight=1, **options)


class Extensions(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.now = 5000
        self.inv = stock.Inventory(os.path.join(directory.name, "stock.db"), clock=lambda: self.now)
        self.inv.receive("main", "unit", 20, 7000)
        self.inv.receive("bad", "withdraw", 1, 7000)
        self.inv.receive("short", "perishable", 1, 5014)
        self.calls = []
        calls = self.calls

        class ObservedQueue(outbox.Outbox):
            def claim_many(self, worker, limit, *, ttl=30):
                calls.append((worker, limit))
                return super().claim_many(worker, limit, ttl=ttl)

        self.box = ObservedQueue(os.path.join(directory.name, "outbox.db"), clock=lambda: self.now)

    def assert_absent(self, key):
        with self.assertRaises(KeyError):
            self.inv.status(key)
        with self.assertRaises(KeyError):
            self.box.get(key)

    def test_feat_fulfill_blocked_and_transfer_override(self):
        options = dict(blocked=["fast"], transfers={"H": 3}, deadline=15, budget=12)
        order = request("via", routing=options, max_total_cents=103)
        original = deepcopy(order)
        result = fulfill.place(self.inv, self.box, order)
        self.assertEqual(result["route"], dict(ids=["in", "out"], arrival=15, cost=3))
        self.assertEqual(result["total_cents"], 103)
        self.assertEqual(self.box.claim("van")["payload"], result)
        self.assertEqual(order, original)

    def test_feat_fulfill_routing_budget_is_freight_only(self):
        order = request("cheap", routing={"budget": 5}, max_total_cents=105)
        result = fulfill.place(self.inv, self.box, order)
        self.assertEqual(result["route"], dict(ids=["slow"], arrival=30, cost=5))
        self.assertEqual(result["total_cents"], 105)

    def test_feat_fulfill_routing_rejection_precedes_order_limit(self):
        for i, routing in enumerate([{"deadline": 9}, {"budget": 4}, {"blocked": ["slow", "fast"]}]):
            key = str(i)
            with self.subTest(routing=routing), self.assertRaises(fulfill.NoRoute):
                fulfill.place(self.inv, self.box, request(key, routing=routing, max_total_cents=0))
            self.assert_absent(key)

    def test_feat_fulfill_total_ceiling_before_writes(self):
        for limit in (0, 111):
            key = str(limit)
            with self.assertRaises(fulfill.OverBudget):
                fulfill.place(self.inv, self.box, request(key, max_total_cents=limit))
            self.assert_absent(key)
        self.assertEqual(self.inv.available("unit"), 20)
        result = fulfill.place(self.inv, self.box, request("exact", max_total_cents=112))
        self.assertEqual(result["total_cents"], 112)
        self.assertEqual(self.inv.status("exact"), "held")

    def test_feat_fulfill_recalled_message_acknowledged(self):
        fulfill.place(self.inv, self.box, request("stop", "withdraw"))
        self.inv.recall("bad")
        self.assertIsNone(fulfill.dispatch_one(self.inv, self.box, "van"))
        self.assertEqual(self.inv.status("stop"), "recalled")
        self.assertEqual(self.box.get("stop")["status"], "done")

    def test_feat_fulfill_batch_claim_order_and_no_refill(self):
        fulfill.place(self.inv, self.box, request("z"))
        interrupted = self.box.claim("interrupted", ttl=3)
        self.inv.ship(interrupted["key"])
        self.now = 5013
        for order in (request("stale", "perishable"), request("cancel"),
                      request("unsafe", "withdraw"), request("a"), request("later")):
            fulfill.place(self.inv, self.box, order)
        self.inv.release("cancel")
        self.inv.recall("bad")
        self.now = 5014
        self.calls.clear()
        self.assertEqual(fulfill.dispatch_many(self.inv, self.box, "backup", 5), ["z", "a"])
        self.assertEqual(self.calls, [("backup", 5)])
        states = dict(z="shipped", stale="expired", cancel="released", unsafe="recalled", a="shipped")
        for key, state in states.items():
            self.assertEqual(self.inv.status(key), state)
            self.assertEqual(self.box.get(key)["status"], "done")
        self.assertEqual(self.box.get("z")["attempts"], 2)
        self.assertEqual(self.box.get("later")["status"], "queued")
        self.assertEqual(self.inv.status("later"), "held")

    def test_feat_fulfill_partial_and_empty_batch(self):
        for key in ("b", "a"):
            fulfill.place(self.inv, self.box, request(key))
        self.assertEqual(fulfill.dispatch_many(self.inv, self.box, "van", 10), ["b", "a"])
        self.assertEqual(fulfill.dispatch_many(self.inv, self.box, "other", 3), [])
        self.assertEqual(self.calls, [("van", 10), ("other", 3)])
        self.assertEqual(self.box.stats(), dict(queued=0, leased=0, dead=0, done=2))
