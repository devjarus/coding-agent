"""Atomic batch leasing and recovery of terminal failures."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.environ["APP_DIR"])
import outbox


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = os.path.join(tmp.name, "dispatch.db")
        self.now = 1000
        self.q = self.reopen()

    def reopen(self):
        return outbox.Outbox(self.db, clock=lambda: self.now)

    def test_feat_outbox_batch_order_shape_and_tokens(self):
        self.q.put("future", 0, priority=10, delay=6)
        self.q.put("later", 1, priority=2, delay=3)
        self.q.put("low", 2)
        self.q.put("z", 3, priority=2)
        self.q.put("a", 4, priority=2)
        self.q.put("top", 5, priority=3)
        self.now += 5
        rows = self.q.claim_many("worker", 4)
        self.assertIsInstance(rows, list)
        self.assertEqual(len(rows), 4)
        for row, (key, payload) in zip(rows, [("top", 5), ("z", 3), ("a", 4), ("later", 1)]):
            self.assertIsInstance(row["token"], str)
            self.assertTrue(row["token"])
            self.assertEqual(row, dict(key=key, payload=payload, token=row["token"], attempt=1))
        self.assertEqual(len({row["token"] for row in rows}), 4)
        with self.assertRaises(outbox.LeaseLost):
            self.q.ack("top", rows[1]["token"])
        self.assertEqual([row["key"] for row in self.q.claim_many("b", 100)], ["low"])
        self.assertEqual(self.q.claim_many("b", 1), [])

    def test_conv_outbox_invalid_batches_lease_nothing(self):
        self.q.put("ready", [])
        for limit in (0, -1, 101, 2.0, True, "5", None):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                self.q.claim_many("a", limit)
        for worker, ttl in [("", 1), (3, 2), ("w", 0), ("w", True), ("w", 2.5)]:
            with self.assertRaises(ValueError):
                self.q.claim_many(worker, 1, ttl=ttl)
        self.assertEqual(self.q.get("ready"), dict(status="queued", attempts=0, last_error=None))

    def test_feat_outbox_batch_expiry_and_retry(self):
        for key in ("a", "b", "c"):
            self.q.put(key, key)
        first = self.q.claim_many("w", 3, ttl=4)
        self.q.ack("b", first[1]["token"])
        self.now += 13
        self.assertEqual(self.q.claim_many("retry", 3), [])
        self.now += 1
        second = self.reopen().claim_many("retry", 3)
        self.assertEqual([(row["key"], row["attempt"]) for row in second], [("a", 2), ("c", 2)])
        self.assertEqual(len({row["token"] for row in first + second}), 5)
        self.assertEqual(self.q.get("c")["last_error"], "expired")

    def test_feat_outbox_concurrent_batches_are_indivisible(self):
        keys = [f"k{i}" for i in range(18)]
        for key in keys:
            self.q.put(key, 0)
        barrier = threading.Barrier(3, timeout=8)

        def consume(worker):
            client = self.reopen()
            barrier.wait()
            return [row["key"] for row in client.claim_many(worker, 6)]

        with ThreadPoolExecutor(max_workers=3) as pool:
            batches = list(pool.map(consume, ["a", "b", "c"]))
        # Worker order can vary. An atomic claim always gets a contiguous block.
        self.assertCountEqual(batches, [keys[:6], keys[6:12], keys[12:]])
        self.assertEqual(self.q.stats()["leased"], 18)

    def test_feat_outbox_dead_in_insertion_order_including_expiry(self):
        self.assertEqual(self.q.dead_letters(), [])
        for key in ("z", "a", "b"):
            self.q.put(key, {}, max_attempts=1)
        rows = [self.q.claim("w", ttl=3) for _ in range(3)]
        self.q.fail("b", rows[2]["token"], "lost")
        self.q.fail("a", rows[1]["token"], "lost")
        self.assertEqual(self.q.dead_letters(), ["a", "b"])
        self.now += 3
        self.assertEqual(self.reopen().dead_letters(), ["z", "a", "b"])

    def test_conv_outbox_redrive_rejects_selection_atomically(self):
        for key in ("dead", "done", "leased", "queued"):
            self.q.put(key, 1, max_attempts=1)
        self.q.fail("dead", self.q.claim("a")["token"], "reason")
        self.q.ack("done", self.q.claim("a")["token"])
        self.q.claim("a")
        bad = [[], "dead", None, ("dead",), ["dead", "dead"], ["dead", ""], [1],
               ["dead", "leased"], ["dead", "done"], ["dead", "queued"]]
        for keys in bad:
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                self.q.redrive(keys)
        with self.assertRaises(KeyError):
            self.q.redrive(["dead", "unknown"])
        other = self.reopen()
        self.assertEqual(other.stats(), dict(queued=1, leased=1, dead=1, done=1))
        self.assertEqual(other.get("dead"), dict(status="dead", attempts=1, last_error="reason"))

    def test_feat_outbox_redrive_preserves_order_policy_and_identity(self):
        for key, priority in [("low", 1), ("z", 5), ("a", 5)]:
            self.q.put(key, {"id": key}, max_attempts=1, priority=priority)
        old = {}
        for _ in range(3):
            row = self.q.claim("w")
            old[row["key"]] = row["token"]
            self.q.fail(row["key"], row["token"], "lost")
        self.now += 2
        self.assertEqual(self.q.redrive(["a", "low", "z"]), 3)
        other = self.reopen()
        self.assertEqual(other.dead_letters(), [])
        self.assertEqual(other.get("z"), dict(status="queued", attempts=0, last_error=None))
        self.assertIs(other.put("z", {"id": "z"}, delay=100), False)
        with self.assertRaises(ValueError):
            other.put("z", {"id": "other"})
        for key in ("z", "a", "low"):
            row = other.claim("w")
            self.assertEqual((row["key"], row["payload"], row["attempt"]), (key, {"id": key}, 1))
            self.assertNotEqual(row["token"], old[key])
            with self.assertRaises(outbox.LeaseLost):
                self.q.ack(key, old[key])
            other.fail(key, row["token"], "again")
        self.assertEqual(self.q.dead_letters(), ["low", "z", "a"])

    def test_feat_outbox_redrive_expired_subset(self):
        for key in ("z", "y", "x"):
            self.q.put(key, 0, max_attempts=1)
            self.q.claim("w", ttl=5)
        self.now += 5
        self.assertEqual(self.q.redrive(["y"]), 1)
        self.assertEqual(self.reopen().dead_letters(), ["z", "x"])
        self.assertEqual(self.q.claim("w")["key"], "y")

    def test_feat_outbox_cli_dead_includes_expired_final_attempt(self):
        self.q.put("茶", 0, max_attempts=1)
        self.q.claim("w")
        self.q.put("b", 0, max_attempts=1)
        self.q.fail("b", self.q.claim("w")["token"], "lost")
        self.q.put("c", 0)
        result = subprocess.run([sys.executable, "-B", "-m", "outbox", self.db, "dead"],
                                cwd=os.environ["APP_DIR"], capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), ["茶", "b"])
