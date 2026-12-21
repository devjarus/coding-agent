"""Observable lease and retry behavior across clients of a single SQLite file."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.environ["APP_DIR"])
import outbox


class Dispatch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = os.path.join(tmp.name, "dispatch.db")
        self.now = 1000
        self.q = self.reopen()

    def reopen(self):
        return outbox.Outbox(self.db, clock=lambda: self.now)

    def test_feat_outbox_snapshot_and_permanent_replay(self):
        key = "o'配送"
        payload = {"z": [1, True, None, {"q": "水"}], "a": 2}
        self.assertIs(self.q.put(key, payload, delay=7), True)
        payload["z"].clear()
        same = {"a": 2, "z": [1, True, None, {"q": "水"}]}
        other = self.reopen()
        self.assertIs(other.put(key, same, priority=9), False)
        self.assertIsNone(self.q.claim("early"))
        self.now += 7
        row = other.claim("w")
        self.assertIsInstance(row["token"], str)
        self.assertTrue(row["token"])
        self.assertEqual(row, dict(key=key, payload=same, attempt=1, token=row["token"]))
        self.assertIs(self.q.put(key, same), False)
        self.assertIsNone(self.q.ack(key, row["token"]))
        self.assertIs(other.put(key, same, delay=5), False)
        with self.assertRaises(ValueError):
            other.put(key, payload)
        self.assertEqual(other.get(key), dict(status="done", attempts=1, last_error=None))
        self.assertIsNone(other.claim("again"))

    def test_feat_outbox_priority_availability_insertion(self):
        self.q.put("later", None, priority=5, delay=3)
        self.q.put("low", False, priority=-1)
        self.q.put("z", 0, priority=5)
        self.q.put("a", "", priority=5)
        self.q.put("high", [], priority=6, delay=5)
        self.now += 4
        rows = [self.q.claim("worker") for _ in range(4)]
        self.assertEqual([row["key"] for row in rows], ["z", "a", "later", "low"])
        self.assertEqual([row["payload"] for row in rows], [0, "", None, False])
        self.assertIsNone(self.q.claim("other"))
        self.now += 1
        self.assertEqual(self.q.claim("other")["key"], "high")

    def test_feat_outbox_doubling_backoff_and_attempt_cap(self):
        self.q.put("x", {}, max_attempts=4)
        tokens = set()
        for attempt, interval in enumerate([10, 20, 40, None], 1):
            row = self.q.claim("w")
            self.assertEqual(row["attempt"], attempt)
            self.assertNotIn(row["token"], tokens)
            tokens.add(row["token"])
            self.now += 2
            reason = f"failed {attempt}"
            self.assertIsNone(self.q.fail("x", row["token"], reason))
            status = "queued" if interval else "dead"
            self.assertEqual(self.q.get("x"), dict(status=status, attempts=attempt, last_error=reason))
            if interval:
                self.now += interval - 1
                self.assertIsNone(self.q.claim("early"))
                self.now += 1
        self.now += 1000
        self.assertIsNone(self.reopen().claim("late"))
        self.assertIs(self.q.put("x", {}), False)

    def test_feat_outbox_recovery_preserves_last_error_and_payload(self):
        self.q.put("x", {"lines": [1, 2]})
        row = self.q.claim("a")
        row["payload"]["lines"].clear()
        self.q.fail("x", row["token"], "network")
        self.now += 10
        other = self.reopen()
        retry = other.claim("b")
        self.assertEqual(retry["payload"], {"lines": [1, 2]})
        self.assertEqual(self.q.get("x"), dict(status="leased", attempts=2, last_error="network"))
        other.ack("x", retry["token"])
        self.assertEqual(self.reopen().get("x"), dict(status="done", attempts=2, last_error="network"))

    def test_feat_outbox_expiry_exactly_at_default_ttl(self):
        self.q.put("x", 1)
        row = self.q.claim("a")
        self.now += 29
        self.assertEqual(self.q.get("x")["status"], "leased")
        self.now += 1
        with self.assertRaises(outbox.LeaseLost):
            self.q.ack("x", row["token"])
        self.assertEqual(self.q.get("x"), dict(status="queued", attempts=1, last_error="expired"))
        self.now += 9
        self.assertIsNone(self.q.claim("b"))
        self.now += 1
        retry = self.q.claim("b")
        self.assertEqual(retry["attempt"], 2)
        self.assertNotEqual(retry["token"], row["token"])

    def test_feat_outbox_late_restart_uses_expiry_as_retry_base(self):
        self.q.put("x", 1)
        self.q.claim("a", ttl=3)
        self.now += 18
        other = self.reopen()
        self.assertEqual(other.claim("b", ttl=5)["attempt"], 2)
        self.now += 24
        self.assertIsNone(self.q.claim("early"))
        self.now += 1
        self.assertEqual(self.q.claim("c", ttl=7)["attempt"], 3)
        self.now += 7
        self.assertEqual(self.reopen().stats(), dict(queued=0, leased=0, done=0, dead=1))
        self.assertEqual(self.q.get("x"), dict(status="dead", attempts=3, last_error="expired"))

    def test_feat_outbox_extend_resets_expiry_from_now(self):
        self.q.put("x", 1, max_attempts=1)
        token = self.q.claim("a", ttl=4)["token"]
        self.now += 3
        self.assertIsNone(self.reopen().extend("x", token, 10))
        self.now += 5
        self.assertEqual(self.q.get("x")["status"], "leased")
        self.q.extend("x", token, 2)
        self.now += 2
        with self.assertRaises(outbox.LeaseLost):
            self.q.extend("x", token, 3)
        self.assertEqual(self.q.get("x")["status"], "dead")

    def test_feat_outbox_wrong_stale_and_finished_tokens(self):
        self.q.put("x", 1)
        old = self.q.claim("a")["token"]
        self.q.fail("x", old, "busy")
        self.now += 10
        token = self.q.claim("a")["token"]
        for bad in ("unknown", old):
            with self.assertRaises(outbox.LeaseLost):
                self.q.fail("x", bad, "wrong")
            with self.assertRaises(outbox.LeaseLost):
                self.q.extend("x", bad, 9)
            with self.assertRaises(outbox.LeaseLost):
                self.q.ack("x", bad)
        self.q.ack("x", token)
        with self.assertRaises(outbox.LeaseLost):
            self.q.ack("x", token)

    def test_conv_outbox_unknown_and_malformed_arguments(self):
        for op, args in [(self.q.get, ()), (self.q.ack, ("t",)),
                         (self.q.extend, ("t", 5)), (self.q.fail, ("t", "busy"))]:
            with self.assertRaises(KeyError):
                op("unknown", *args)
            with self.assertRaises(ValueError):
                op("", *args)
        self.q.put("x", 1)
        for bad in ("", None, 2):
            with self.assertRaises(ValueError):
                self.q.put(bad, 2)
            with self.assertRaises(ValueError):
                self.q.claim(bad)
        token = self.q.claim("w")["token"]
        for bad in ("", None, 2):
            with self.assertRaises(ValueError):
                self.q.ack("x", bad)
        with self.assertRaises(ValueError):
            self.q.fail("x", token, 42)
        self.q.ack("x", token)

    def test_conv_outbox_invalid_schedules_do_not_change_state(self):
        invalid = {"priority": [True, 1.5, "1"], "delay": [False, -1, 1.5, "1"],
                   "max_attempts": [0, -1, True, 1.5, "1"]}
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    self.q.put("x", [], **{field: value})
        self.assertEqual(self.q.stats(), dict(queued=0, leased=0, done=0, dead=0))
        self.q.put("x", [])
        for ttl in (0, -1, True, 1.5, "1"):
            with self.assertRaises(ValueError):
                self.q.claim("w", ttl=ttl)
        row = self.q.claim("w")
        for ttl in (0, -1, True, 1.5, "1"):
            with self.assertRaises(ValueError):
                self.q.extend("x", row["token"], ttl)
        self.now += 29
        self.q.ack("x", row["token"])

    def test_feat_outbox_concurrent_consumers_across_processes(self):
        keys = [f"k{i}" for i in range(24)]
        for key in keys:
            self.q.put(key, None)
        script = """
import json, sys, outbox
q = outbox.Outbox(sys.argv[1], clock=lambda: 1000)
print(json.dumps([q.claim(sys.argv[2])["key"] for _ in range(6)]))
"""

        def consume(worker):
            result = subprocess.run([sys.executable, "-B", "-c", script, self.db, worker],
                                    cwd=os.environ["APP_DIR"], capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        with ThreadPoolExecutor(max_workers=4) as pool:
            batches = list(pool.map(consume, ["a", "b", "c", "d"]))
        self.assertCountEqual([key for batch in batches for key in batch], keys)
        self.assertEqual(self.q.stats()["leased"], len(keys))

    def test_feat_outbox_stats_cli_uses_real_clock_and_sqlite(self):
        self.q.put("done", 1)
        self.q.ack("done", self.q.claim("a")["token"])
        self.q.put("expired", 2, max_attempts=1)
        self.q.claim("b")
        self.q.put("pending", 3)
        self.assertEqual(self.q.stats(), dict(queued=1, leased=1, dead=0, done=1))
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        self.assertTrue(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall())
        proc = subprocess.run([sys.executable, "-B", "-m", "outbox", self.db, "stats"],
                              cwd=os.environ["APP_DIR"], capture_output=True, text=True, timeout=5)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), dict(queued=1, leased=0, dead=1, done=1))
