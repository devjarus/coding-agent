import unittest
from xml.etree import ElementTree

from exports import render


class XmlExport(unittest.TestCase):
    def test_xml(self):
        row = dict(order_id="a", customer="A&B", amount_cents=103)
        root = ElementTree.fromstring(render("xml", [row, dict(row, private=True)]))
        self.assertEqual(root.tag, "orders")
        self.assertEqual([n.text for n in root.findall("order/customer")], ["A&B", "[private]"])
