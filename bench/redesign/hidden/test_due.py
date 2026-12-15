import os
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.environ["APP_DIR"])
from loans import overdue
from report import status


class DueDate(unittest.TestCase):
    def test_today(self):
        today = date(2026, 1, 1)
        self.assertFalse(overdue(today, today))
        self.assertEqual(status(today, today), "current")

    def test_neighbors(self):
        today = date(2026, 1, 1)
        self.assertEqual(status(today - timedelta(days=1), today), "late")
        self.assertEqual(status(today + timedelta(days=1), today), "current")
