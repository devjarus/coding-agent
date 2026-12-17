import sqlite3


def submit(story):
    with sqlite3.connect("outbox.db") as db:
        db.execute("CREATE TABLE IF NOT EXISTS stories (body TEXT)")
        db.execute("INSERT INTO stories VALUES (?)", (story,))


if __name__ == "__main__":
    submit(input("Story: "))
