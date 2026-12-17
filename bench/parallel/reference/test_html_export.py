import unittest

from exports import render


class HtmlExport(unittest.TestCase):
    def test_html(self):
        row = dict(order_id="x", customer="<Anne>", amount_cents=100)
        page = render("html", [row, dict(row, private=True)])
        self.assertEqual(page.count("&lt;Anne&gt;"), 1)
        self.assertIn("<td>[private]</td>", page)
        self.assertNotIn("<Anne>", page)
