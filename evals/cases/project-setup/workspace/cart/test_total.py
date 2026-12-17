import unittest
from cart import total


class Checkout(unittest.TestCase):
    def test_total(self):
        self.assertEqual(total([200, 300]), 450)
