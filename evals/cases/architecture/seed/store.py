import sqlite3


def oldest():
    with sqlite3.connect("outbox.db") as db:
        db.row_factory = sqlite3.Row
        return db.execute("SELECT rowid, body FROM stories ORDER BY rowid LIMIT 1").fetchone()


def remove(row):
    with sqlite3.connect("outbox.db") as db:
        db.execute("DELETE FROM stories WHERE rowid = ?", (row,))
