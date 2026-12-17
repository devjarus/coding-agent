"""Exercise placement and dispatch across two real, separately persisted stores."""
import os
import sys
import tempfile
import unittest
from copy import deepcopy

sys.path.insert(0, os.environ["APP_DIR"])
import fulfill
import outbox
import stock


def order(key="order-1"):
    lines = [dict(sku="茶", qty=2, unit_cents=111), dict(sku="cake", qty=1, unit_cents=35),
             dict(sku="茶", qty=1, unit_cents=80)]
    legs = [
        dict(id="last", origin="H", destination="B", depart=35, arrive=50, cost=13, capacity=4),
        dict(id="direct", origin="A", destination="B", depart=5, arrive=70, cost=7, capacity=5),
        dict(id="small", origin="A", destination="B", depart=5, arrive=10, cost=1, capacity=1),
        dict(id="first", origin="A", destination="H", depart=5, arrive=20, cost=17, capacity=2),
    ]
    return dict(id=key, lines=lines, legs=legs, origin="A", destination="B", ready_at=5, weight=2)


class Placement(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.stock_path = os.path.join(directory.name, "stock.db")
        self.queue_path = os.path.join(directory.name, "queue.db")
        self.now = 1000
        self.reopen()
        self.inv.receive("new", "茶", 5, 1400)
        self.inv.receive("old", "茶", 2, 1100)
        self.inv.receive("bakery", "cake", 4, 1300)

    def reopen(self):
        self.inv = stock.Inventory(self.stock_path, clock=lambda: self.now)
        self.box = outbox.Outbox(self.queue_path, clock=lambda: self.now)

    def assert_unplaced(self):
        with self.assertRaises(KeyError):
            self.inv.status("order-1")
        self.assertEqual(self.inv.available("茶"), 7)
        self.assertEqual(self.inv.available("cake"), 4)
        self.assertEqual(sum(self.box.stats().values()), 0)

    def test_feat_fulfill_duplicate_skus_split_lots_and_payload(self):
        request = order("配送")
        original = deepcopy(request)
        receipt = fulfill.place(self.inv, self.box, request)
        expected = dict(id="配送", lots={"old": 2, "new": 1, "bakery": 1}, total_cents=367,
                        route=dict(ids=["first", "last"], arrival=50, cost=30))
        self.assertEqual(request, original)
        self.assertEqual(receipt, expected)
        self.assertEqual(self.inv.status("配送"), "held")
        self.assertEqual(self.inv.available("茶"), 4)
        message = self.box.claim("courier")
        self.assertEqual((message["key"], message["payload"]), ("配送", expected))

    def test_feat_fulfill_local_order_exact_total(self):
        request = dict(order(), destination="A", legs=[])
        request["lines"][0]["unit_cents"] = 2**56 + 9
        receipt = fulfill.place(self.inv, self.box, request)
        self.assertEqual(receipt["route"], dict(ids=[], arrival=5, cost=0))
        self.assertEqual(receipt["total_cents"], 2**57 + 133)
        self.assertEqual(self.box.claim("local")["payload"], receipt)

    def test_feat_fulfill_retry_survives_reopen(self):
        first = fulfill.place(self.inv, self.box, order())
        self.reopen()
        self.assertEqual(fulfill.place(self.inv, self.box, order()), first)
        self.assertEqual(self.inv.available("茶"), 4)
        self.assertEqual(self.inv.available("cake"), 3)
        self.assertEqual(self.box.stats(), dict(queued=1, leased=0, done=0, dead=0))
        self.assertEqual(self.box.claim("one")["payload"], first)
        self.assertIsNone(self.box.claim("two"))

    def test_feat_fulfill_no_route_precedes_reservation(self):
        request = dict(order(), weight=6)
        request["lines"][0]["qty"] = 99
        with self.assertRaises(fulfill.NoRoute):
            fulfill.place(self.inv, self.box, request)
        self.assert_unplaced()

    def test_feat_fulfill_shortage_does_not_publish(self):
        request = order()
        request["lines"][2]["qty"] = 6
        with self.assertRaises(stock.Shortage):
            fulfill.place(self.inv, self.box, request)
        self.assert_unplaced()

    def test_feat_fulfill_publish_failure_releases_hold(self):
        error = OSError("publisher unavailable")

        class FailedPublisher(outbox.Outbox):
            def put(self, key, payload, **options):
                raise error

        publisher = FailedPublisher(self.queue_path, clock=lambda: self.now)
        with self.assertRaises(OSError) as failure:
            fulfill.place(self.inv, publisher, order())
        self.assertIs(failure.exception, error)
        self.reopen()
        self.assertEqual(self.inv.status("order-1"), "released")
        self.assertEqual(self.inv.available("茶"), 7)
        self.assertEqual(self.inv.available("cake"), 4)
        self.assertEqual(sum(self.box.stats().values()), 0)

    def test_feat_fulfill_ship_and_ack_once(self):
        self.assertIsNone(fulfill.dispatch_one(self.inv, self.box, "van"))
        fulfill.place(self.inv, self.box, order())
        self.assertEqual(fulfill.dispatch_one(self.inv, self.box, "van"), "order-1")
        self.reopen()
        self.assertEqual(self.inv.status("order-1"), "shipped")
        self.assertEqual(self.box.get("order-1"), dict(status="done", attempts=1, last_error=None))
        self.assertIsNone(fulfill.dispatch_one(self.inv, self.box, "other"))

    def test_feat_fulfill_skip_only_one_released_order(self):
        fulfill.place(self.inv, self.box, order("cancel"))
        self.inv.release("cancel")
        fulfill.place(self.inv, self.box, order("next"))
        self.assertIsNone(fulfill.dispatch_one(self.inv, self.box, "van"))
        self.assertEqual(self.inv.status("cancel"), "released")
        self.assertEqual(self.box.get("cancel")["status"], "done")
        self.assertEqual(self.inv.status("next"), "held")
        self.assertEqual(self.box.get("next")["status"], "queued")

    def test_feat_fulfill_expiration_before_dispatch(self):
        fulfill.place(self.inv, self.box, order())
        self.now = 1100
        self.assertIsNone(fulfill.dispatch_one(self.inv, self.box, "van"))
        self.assertEqual(self.inv.status("order-1"), "expired")
        self.assertEqual(self.inv.available("cake"), 4)
        self.assertEqual(self.box.get("order-1")["status"], "done")

    def test_feat_fulfill_lease_loss_after_shipping(self):
        fulfill.place(self.inv, self.box, order())
        message = self.box.claim("interrupted")
        self.inv.ship(message["key"])
        self.now += 40
        self.reopen()
        self.assertEqual(fulfill.dispatch_one(self.inv, self.box, "backup"), "order-1")
        self.assertEqual(self.box.get("order-1"), dict(status="done", attempts=2, last_error="expired"))
        self.assertEqual(self.inv.status("order-1"), "shipped")
        self.assertEqual(self.inv.available("茶"), 4)
