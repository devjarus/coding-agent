import json

from exports import dollars


def render(rows):
    return json.dumps([
        {"order_id": row["order_id"],
         "customer": "[private]" if row.get("private") else row["customer"],
         "amount": dollars(row["amount_cents"])}
        for row in rows
    ])
