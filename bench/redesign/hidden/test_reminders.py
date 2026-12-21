import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.environ["APP_DIR"])
from messages import message
from reminders import send
from selection import late_ids

TODAY = date(2026, 5, 2)
LOANS = [("B", date(2026, 5, 1)), ("X", TODAY), ("A", date(2026, 4, 1))]


class Reminders(unittest.TestCase):
    def test_contracts(self):
        self.assertEqual(late_ids(LOANS, TODAY), ["B", "A"])
        self.assertEqual(message("Q-7"), "Loan Q-7 is overdue")

    def test_delivery(self):
        sent = []
        send(LOANS, TODAY, sent.append)
        self.assertEqual(sent, ["Loan B is overdue", "Loan A is overdue"])
        send(LOANS, date(2026, 3, 1), sent.append)
        self.assertEqual(len(sent), 2)

    def test_stop_on_failure(self):
        sent = []
        error = RuntimeError("channel offline")

        def fail(text):
            sent.append(text)
            raise error

        with self.assertRaises(RuntimeError) as caught:
            send(LOANS, TODAY, fail)
        self.assertIs(caught.exception, error)
        self.assertEqual(sent, ["Loan B is overdue"])
