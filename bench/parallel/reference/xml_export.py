from xml.etree import ElementTree

from exports import dollars


def render(rows):
    root = ElementTree.Element("orders")
    for row in rows:
        item = ElementTree.SubElement(root, "order")
        name = "[private]" if row.get("private") else row["customer"]
        ElementTree.SubElement(item, "order_id").text = row["order_id"]
        ElementTree.SubElement(item, "customer").text = name
        ElementTree.SubElement(item, "amount").text = dollars(row["amount_cents"])
    return ElementTree.tostring(root, encoding="unicode")
