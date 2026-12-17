"""Disruptions, constrained quotes and ranked backups."""
import json
import os
import subprocess
import sys
import unittest
from copy import deepcopy
from itertools import islice, product

sys.path.insert(0, os.environ["APP_DIR"])
import routes


def leg(key, start, end, depart, arrive, cost):
    return dict(id=key, origin=start, destination=end, depart=depart,
                arrive=arrive, cost=cost, capacity=5)


def quote(arrival, cost, *ids):
    return dict(ids=list(ids), arrival=arrival, cost=cost)


class BackupRoutes(unittest.TestCase):
    def test_feat_routes_outages_are_per_request(self):
        legs = [leg("p", "A", "B", 1, 2, 1), leg("q", "B", "Z", 17, 20, 2),
                leg("Q", "B", "Z", 17, 21, 5), leg("s", "A", "Z", 1, 30, 8)]
        options = dict(blocked=["s", "q", "missing", "s"], transfers={"B": 10})
        before = deepcopy((legs, options))
        args = (legs, "A", "Z", 0, 1)
        self.assertEqual(routes.plan(*args, **options), quote(21, 6, "p", "Q"))
        self.assertEqual(routes.alternatives(*args, **options), [quote(21, 6, "p", "Q")])
        self.assertEqual((legs, options), before)
        self.assertEqual(routes.plan(*args), quote(20, 3, "p", "q"))

    def test_feat_routes_transfer_override_only_at_named_stop(self):
        legs = [leg("a", "A", "B", 2, 4, 3), leg("b", "B", "C", 4, 9, 1),
                leg("early", "C", "Z", 23, 25, 1), leg("c", "C", "Z", 24, 30, 4)]
        args = (legs, "A", "Z", 2, 1)
        self.assertEqual(routes.plan(*args, transfers={"A": 100, "B": 0}),
                         quote(30, 8, "a", "b", "c"))
        self.assertIsNone(routes.plan(*args, transfers={"B": 0, "C": 16}))
        self.assertEqual(routes.alternatives(*args, transfers={"B": 1}), [])

    def test_feat_routes_total_budget_and_deadline_are_inclusive(self):
        legs = [leg("fast", "A", "Z", 2, 21, 10), leg("a", "A", "B", 1, 5, 4),
                leg("b", "B", "Z", 20, 23, 5), leg("slow", "A", "Z", 0, 24, 0)]
        args = (legs, "A", "Z", 0, 1)
        self.assertEqual(routes.plan(*args, budget=9, deadline=23), quote(23, 9, "a", "b"))
        self.assertEqual(routes.alternatives(*args, budget=9),
                         [quote(23, 9, "a", "b"), quote(24, 0, "slow")])
        self.assertIsNone(routes.plan(*args, budget=8, deadline=23))
        self.assertEqual(routes.alternatives(*args, budget=9, deadline=22), [])
        self.assertEqual(routes.plan(*args, budget=0), quote(24, 0, "slow"))

    def test_feat_routes_local_delivery_with_limits(self):
        args = ([], "A", "A", 4, 1)
        self.assertEqual(routes.alternatives(*args, budget=0, deadline=4), [quote(4, 0)])
        self.assertIsNone(routes.plan(*args, deadline=3))
        self.assertEqual(routes.alternatives(*args, deadline=3), [])

    def test_feat_routes_rank_shared_prefixes_and_suffixes(self):
        legs = [leg("p", "A", "B", 0, 5, 1), leg("b", "B", "C", 20, 22, 2),
                leg("a", "B", "C", 21, 24, 2), leg("cheap", "B", "C", 20, 21, 0),
                leg("q", "C", "Z", 39, 44, 3), leg("x", "A", "Z", 5, 44, 6),
                leg("y", "A", "Z", 0, 45, 0)]
        args = (legs, "A", "Z", 0, 5)
        expected = [quote(44, 4, "p", "cheap", "q"), quote(44, 6, "x"),
                    quote(44, 6, "p", "a", "q"), quote(44, 6, "p", "b", "q"),
                    quote(45, 0, "y")]
        self.assertEqual(routes.alternatives(*args), expected[:3])
        self.assertEqual(routes.alternatives(*args, limit=1), expected[:1])
        self.assertEqual(routes.alternatives(legs[::-1], *args[1:], limit=10), expected)

    def test_feat_routes_return_to_origin_and_stop_at_delivery(self):
        legs = [leg("out", "A", "B", 0, 1, 0), leg("back", "B", "A", 16, 17, 0),
                leg("direct", "A", "Z", 20, 25, 1), leg("leave", "Z", "A", 40, 41, 0),
                leg("later", "A", "Z", 44, 50, 5)]
        args = (legs, "A", "Z", 0, 1)
        expected = [quote(25, 1, "direct"), quote(25, 1, "out", "back", "direct"),
                    quote(50, 5, "later"), quote(50, 5, "out", "back", "later")]
        self.assertEqual(routes.alternatives(*args, transfers={"A": 3}, limit=10), expected)
        self.assertEqual(routes.alternatives(*args, transfers={"A": 4}),
                         [expected[0], *expected[2:]])

    def test_feat_routes_many_parallel_backups(self):
        legs = [leg(f"{i}{suffix}", str(i), str(i + 1), i * 16, i * 16 + 1, 0)
                for i in range(12) for suffix in "ba"]
        expected = [quote(177, 0, *(f"{i}{letter}" for i, letter in enumerate(choices)))
                    for choices in islice(product("ab", repeat=12), 10)]
        self.assertEqual(routes.alternatives(legs, "0", "12", 0, 1, limit=10), expected)

    def test_conv_routes_validate_options_and_disabled_legs(self):
        args = ([], "A", "A", 0, 1)
        for limit in (0, 11, 1.0, True, None):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                routes.alternatives(*args, limit=limit)
        invalid = {
            "blocked": ("x", {}, [1], [" "]),
            "transfers": ([], {"": 2}, {"A": True}, {"B": -1}, {4: 2}),
            "deadline": (True, -1, "2"),
            "budget": (False, -1, 2.0),
        }
        for function in (routes.plan, routes.alternatives):
            for key, values in invalid.items():
                for value in values:
                    with self.subTest(key=key, value=value, api=function), self.assertRaises(ValueError):
                        function(*args, **{key: value})
            with self.assertRaises(ValueError):
                function([leg("bad", "X", "Y", 0, 0, 9)], "A", "Z", 0, 1, blocked=["bad"])

    def test_feat_routes_cli_options_select_output_shape(self):
        request = dict(legs=[leg("x", "A", "Z", 0, 1, 1), leg("y", "A", "Z", 2, 4, 0)],
                       origin="A", destination="Z", ready_at=0, weight=1, blocked=["x"],
                       transfers=None, deadline=4, budget=None)
        result = quote(4, 0, "y")
        for update, expected in (({}, result), ({"limit": 1}, [result]), ({"limit": 0}, None)):
            proc = subprocess.run([sys.executable, "-B", "routes.py"], cwd=os.environ["APP_DIR"],
                                  input=json.dumps({**request, **update}), capture_output=True,
                                  text=True, timeout=5)
            if expected is None:
                self.assertEqual((proc.returncode, proc.stdout), (2, ""))
                self.assertTrue(proc.stderr.strip())
                self.assertNotIn("Traceback", proc.stderr)
            else:
                self.assertEqual((proc.returncode, proc.stderr), (0, ""))
                self.assertEqual(json.loads(proc.stdout), expected)
