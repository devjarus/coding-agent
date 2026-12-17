from html import escape

from exports import FIELDS, dollars


def render(rows):
    header = "".join(f"<th>{field}</th>" for field in FIELDS)
    result = [f"<table><thead><tr>{header}</tr></thead><tbody>"]
    for row in rows:
        name = "[private]" if row.get("private") else row["customer"]
        result.append(f'<tr><td>{escape(row["order_id"])}</td><td>{escape(name)}</td>'
                      f'<td>{dollars(row["amount_cents"])}</td></tr>')
    return "".join(result) + "</tbody></table>"
