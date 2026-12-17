"""Reference delivery queue for calibrating the fulfillment benchmark."""
from contextlib import contextmanager
import json
import sqlite3
import sys
import time
from uuid import uuid4


class LeaseLost(Exception):
    pass


def name(value):
    if not isinstance(value, str) or not value:
        raise ValueError('expected a nonempty string')


def integer(value, minimum=None):
    if type(value) != int or minimum is not None and value < minimum:
        raise ValueError('invalid integer')


class Outbox:
    def __init__(self, db_path, clock=time.time):
        self.clock = clock
        self.db = sqlite3.connect(db_path, timeout=30, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        # SQLite INTEGER stops at 2**63-1, but the queue accepts Python integers.
        self.db.create_collation('numeric_text', lambda a, b: (int(a) > int(b)) - (int(a) < int(b)))
        self.db.execute("""CREATE TABLE IF NOT EXISTS messages (
            key TEXT UNIQUE, payload TEXT, ready TEXT COLLATE numeric_text, priority TEXT COLLATE numeric_text,
            max_attempts TEXT, attempts INTEGER DEFAULT 0, status TEXT DEFAULT 'queued',
            worker TEXT, token TEXT, expiry TEXT COLLATE numeric_text, last_error TEXT)""")

    @contextmanager
    def transaction(self):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            now = int(self.clock())
            expired = self.db.execute("SELECT * FROM messages WHERE status='leased' AND expiry<=?", (str(now),))
            for row in expired.fetchall():
                self._fail(row, int(row['expiry']), 'expired')
            yield now

    def _fail(self, row, at, reason):
        status = 'dead' if row['attempts'] == int(row['max_attempts']) else 'queued'
        ready = at + 10 * 2 ** (row['attempts'] - 1)
        self.db.execute('UPDATE messages SET status=?,last_error=?,ready=?,token=NULL WHERE key=?',
                        (status, reason, str(ready), row['key']))

    def _row(self, key, token=None):
        name(key)
        row = self.db.execute('SELECT * FROM messages WHERE key=?', (key,)).fetchone()
        if not row:
            raise KeyError(key)
        if token is not None and (row['status'] != 'leased' or row['token'] != token):
            raise LeaseLost(key)
        return row

    def put(self, key, payload, *, delay=0, priority=0, max_attempts=3):
        name(key)
        integer(delay, 0)
        integer(max_attempts, 1)
        integer(priority)
        data = json.dumps(payload, sort_keys=True)
        with self.transaction() as now:
            prior = self.db.execute('SELECT payload FROM messages WHERE key=?', (key,)).fetchone()
            if prior:
                if data != prior[0]:
                    raise ValueError('conflicting payload')
                return False
            self.db.execute('INSERT INTO messages(key,payload,ready,priority,max_attempts) VALUES (?,?,?,?,?)',
                            (key, data, str(now + delay), str(priority), str(max_attempts)))
            return True

    def claim_many(self, worker, limit, *, ttl=30):
        name(worker)
        integer(ttl, 1)
        integer(limit, 1)
        if limit > 100:
            raise ValueError('oversized batch')
        jobs = []
        with self.transaction() as now:
            rows = self.db.execute("""SELECT * FROM messages WHERE status='queued' AND ready<=?
                                      ORDER BY priority DESC, ready, rowid LIMIT ?""", (str(now), limit))
            for row in rows.fetchall():
                token = uuid4().hex
                self.db.execute("""UPDATE messages SET status='leased',worker=?,token=?,expiry=?,
                                   attempts=attempts+1 WHERE key=?""", (worker, token, str(now+ttl), row['key']))
                jobs.append(dict(key=row['key'], payload=json.loads(row['payload']),
                                 attempt=row['attempts']+1, token=token))
        return jobs

    def claim(self, worker, *, ttl=30):
        jobs = self.claim_many(worker, 1, ttl=ttl)
        return jobs[0] if jobs else None

    def ack(self, key, token):
        name(token)
        with self.transaction():
            self._row(key, token)
            self.db.execute("UPDATE messages SET status='done',token=NULL WHERE key=?", (key,))

    def extend(self, key, token, ttl):
        name(token)
        integer(ttl, 1)
        with self.transaction() as now:
            self._row(key, token)
            self.db.execute('UPDATE messages SET expiry=? WHERE key=?', (str(now + ttl), key))

    def fail(self, key, token, reason):
        name(token)
        if not isinstance(reason, str):
            raise ValueError('reason must be a string')
        with self.transaction() as now:
            self._fail(self._row(key, token), now, reason)

    def get(self, key):
        with self.transaction():
            row = self._row(key)
            return {k: row[k] for k in ('status', 'attempts', 'last_error')}

    def stats(self):
        with self.transaction():
            result = dict.fromkeys(['queued', 'leased', 'dead', 'done'], 0)
            result.update(self.db.execute('SELECT status,count(*) FROM messages GROUP BY status'))
            return result

    def dead_letters(self):
        with self.transaction():
            return [r[0] for r in self.db.execute("SELECT key FROM messages WHERE status='dead' ORDER BY rowid")]

    def redrive(self, keys):
        if not isinstance(keys, list) or not keys:
            raise ValueError('expected nonempty list')
        for key in keys:
            name(key)
        if len(set(keys)) != len(keys):
            raise ValueError('duplicate key')
        with self.transaction() as now:
            rows = [self._row(key) for key in keys]
            if any(r['status'] != 'dead' for r in rows):
                raise ValueError('not dead')
            self.db.executemany("""UPDATE messages SET status='queued',ready=?,attempts=0,
                                   last_error=NULL WHERE key=?""", [(str(now), key) for key in keys])
            return len(rows)


if __name__ == '__main__':
    queue = Outbox(sys.argv[1])
    print(json.dumps({'stats': queue.stats, 'dead': queue.dead_letters}[sys.argv[2]]()))
