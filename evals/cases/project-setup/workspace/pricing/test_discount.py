import unittest
from pricing import discount


class Pricing(unittest.TestCase):
    def test_single_item(self):
        self.assertEqual(discount([19]), 1)
