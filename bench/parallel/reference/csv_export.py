import csv
import io

from exports import FIELDS, dollars


def render(rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(FIELDS)
    for row in rows:
        name = "[private]" if row.get("private") else row["customer"]
        writer.writerow([row["order_id"], name, dollars(row["amount_cents"])])
    return stream.getvalue()
