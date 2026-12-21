"""Freight quote acceptance tests. Exercise only the public API and CLI."""
import json
import os
import subprocess
import sys
import unittest
from copy import deepcopy

sys.path.insert(0, os.environ["APP_DIR"])
import routes


def leg(key, start, end, depart, arrive, cost, capacity=10):
    return dict(id=key, origin=start, destination=end, depart=depart,
                arrive=arrive, cost=cost, capacity=capacity)


def command(text):
    return subprocess.run([sys.executable, "-B", "routes.py"], cwd=os.environ["APP_DIR"],
                          input=text, capture_output=True, text=True, timeout=5)


class FreightQuotes(unittest.TestCase):
    def test_feat_routes_first_departure_and_flat_cost(self):
        legs = [leg("missed", "A", "Z", 4, 8, 2),
                leg("full", "A", "Z", 5, 9, 1, 0),
                leg("exact", "A", "Z", 5, 10, 9007199254740993, 7)]
        self.assertEqual(routes.plan(legs, "A", "Z", 5, 7),
                         dict(ids=["exact"], arrival=10, cost=9007199254740993))
        self.assertIsNone(routes.plan(legs, "A", "Z", 6, 7))

    def test_feat_routes_transfer_boundary_and_capacity(self):
        legs = [leg("pickup", "A", "B", 0, 5, 3),
                leg("tight", "B", "Z", 19, 23, 4),
                leg("small", "B", "Z", 20, 24, 6, 3),
                leg("fits", "B", "Z", 20, 30, 12, 4)]
        self.assertEqual(routes.plan(legs, "A", "Z", 0, 4),
                         dict(ids=["pickup", "fits"], arrival=30, cost=15))
        self.assertIsNone(routes.plan(legs, "A", "Z", 0, 5))

    def test_feat_routes_earliest_delivery_beats_cheapest(self):
        legs = [leg("direct", "A", "Z", 0, 70, 1),
                leg("express", "B", "Z", 40, 65, 80),
                leg("connector", "A", "B", 20, 25, 30)]
        self.assertEqual(routes.plan(legs, "A", "Z", 0, 1),
                         dict(ids=["connector", "express"], arrival=65, cost=110))

    def test_feat_routes_later_feed_can_win_on_price(self):
        legs = [leg("early", "A", "B", 1, 30, 8),
                leg("later", "A", "B", 10, 35, 2),
                leg("late", "A", "B", 11, 36, 0),
                leg("trunk", "B", "Z", 50, 60, 3),
                leg("direct", "A", "Z", 10, 60, 6)]
        self.assertEqual(routes.plan(legs, "A", "Z", 0, 1),
                         dict(ids=["later", "trunk"], arrival=60, cost=5))

    def test_feat_routes_fewer_legs_before_id_order(self):
        legs = [leg("a", "A", "B", 0, 5, 1),
                leg("b", "B", "Z", 20, 30, 1),
                leg("z", "A", "Z", 15, 30, 2)]
        self.assertEqual(routes.plan(legs, "A", "Z", 0, 1),
                         dict(ids=["z"], arrival=30, cost=2))

    def test_feat_routes_compare_whole_id_sequence(self):
        legs = [leg("start", "A", "B", 0, 3, 0),
                leg("2", "B", "C", 18, 20, 2), leg("a", "C", "Z", 35, 40, 3),
                leg("10", "B", "D", 18, 20, 3), leg("z", "D", "Z", 35, 40, 2)]
        for timetable in (legs, legs[::-1], legs[2:] + legs[:2]):
            self.assertEqual(routes.plan(timetable, "A", "Z", 0, 1),
                             dict(ids=["start", "10", "z"], arrival=40, cost=5))

    def test_feat_routes_local_delivery_and_disconnected_stations(self):
        self.assertEqual(routes.plan([], "空港", "空港", 98, 10),
                         dict(ids=[], arrival=98, cost=0))
        self.assertIsNone(routes.plan([], "A", "B", 0, 1))
        legs = [leg("one", "A", "B", 0, 10, 0), leg("two", "B", "A", 25, 30, 0),
                leg("other", "C", "Z", 45, 50, 0)]
        self.assertIsNone(routes.plan(legs, "A", "Z", 0, 1))
        self.assertIsNone(routes.plan(legs, "unknown", "A", 0, 1))

    def test_conv_routes_exact_text_and_independent_quotes(self):
        legs = [leg(" 終 ", "B ", "Z", 5100, 5102, 0),
                leg("wrong1", "B", "Z", 2000, 2010, 0),
                leg("wrong2", "b ", "Z", 2000, 2011, 0),
                leg("始", "A", "B ", 1439, 1450, 0, 1)]
        original = deepcopy(legs)
        for _ in range(2):
            self.assertEqual(routes.plan(legs, "A", "Z", 1439, 1),
                             dict(ids=["始", " 終 "], arrival=5102, cost=0))
            self.assertEqual(legs, original)

    def test_feat_routes_long_timetable_with_parallel_legs(self):
        legs = []
        for i in range(200):
            args = (str(i), str(i + 1), i * 16, i * 16 + 1, 2)
            if i % 20 == 0:
                legs.append(leg(f"z{i}", *args))
            legs.append(leg(f"a{i}", *args))
        self.assertEqual(routes.plan(legs[::-1], "0", "200", 0, 2),
                         dict(ids=[f"a{i}" for i in range(200)], arrival=3185, cost=400))

    def test_conv_routes_query_validation(self):
        for index, bad in enumerate(((None, {}, ()), ("", " \t", 123), ([], None, " "),
                                     (-1, 1.0, True, "0"), (-1, 0, 1.0, True, "2"))):
            for value in bad:
                args = [[], "A", "B", 0, 1]
                args[index] = value
                with self.subTest(args=args), self.assertRaises(ValueError):
                    routes.plan(*args)

    def test_conv_routes_complete_timetable_validation(self):
        good = leg("one", "A", "B", 0, 5, 1)
        other = leg("two", "X", "Y", 3, 6, 2)
        invalid = [None, {}, dict(other, extra=1), dict(other, id="one"),
                   dict(other, origin="Y"), dict(other, depart=6), dict(other, arrive=2),
                   {k: v for k, v in other.items() if k != "capacity"}]
        for key in ("id", "origin", "destination"):
            invalid.extend(dict(other, **{key: value}) for value in (" \t", 2, []))
        for key in ("depart", "arrive", "capacity", "cost"):
            invalid.extend(dict(other, **{key: value}) for value in (-1, True, 7.0, "3"))
        for row in invalid:
            with self.subTest(row=row), self.assertRaises(ValueError):
                routes.plan([good, row], "A", "B", 0, 1)
        with self.assertRaises(ValueError):
            routes.plan([good, good], "A", "A", 0, 1)

    def test_feat_routes_cli_quote_and_unreachable(self):
        request = dict(legs=[leg("直行", "A", "Z", 4, 15, 5)],
                       origin="A", destination="Z", ready_at=4, weight=1)
        for expected in (dict(ids=["直行"], arrival=15, cost=5), None):
            result = command(json.dumps(request))
            self.assertEqual((result.returncode, result.stderr), (0, ""))
            self.assertEqual(json.loads(result.stdout), expected)
            request["ready_at"] += 1

    def test_conv_routes_cli_invalid_request(self):
        request = dict(legs=[], origin="A", destination="Z", ready_at=0, weight=1)
        for text in ("{", "[]", "{}", json.dumps(dict(request, weight=0)),
                     json.dumps(dict(request, currency="USD"))):
            with self.subTest(text=text):
                result = command(text)
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertTrue(result.stderr.strip())
                self.assertNotIn("Traceback", result.stderr)
