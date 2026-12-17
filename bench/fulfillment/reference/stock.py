"""SQLite inventory with first-expiry-first-out allocation."""
import argparse
from contextlib import closing, contextmanager
import json
import math
import sqlite3
import time


class Shortage(Exception):
    """A requested SKU cannot be filled."""


def _identifier(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected a nonblank identifier")


def _quantity(value):
    if type(value) is not int or value <= 0:
        raise ValueError("expected a positive integer quantity")


class Inventory:
    def __init__(self, db_path, clock=time.time):
        self.db_path = db_path
        self.clock = clock
        with closing(sqlite3.connect(db_path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS stock_lots (
                    lot_id TEXT PRIMARY KEY, sku TEXT NOT NULL,
                    received INTEGER NOT NULL, expires_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS stock_orders (
                    order_id TEXT PRIMARY KEY, items TEXT NOT NULL, state TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS stock_picks (
                    order_id TEXT NOT NULL, lot_id TEXT NOT NULL, units INTEGER NOT NULL,
                    PRIMARY KEY (order_id, lot_id)
                );
                CREATE TABLE IF NOT EXISTS stock_recalls (
                    lot_id TEXT PRIMARY KEY, report TEXT NOT NULL
                );
            """)

    @contextmanager
    def _operation(self):
        with closing(sqlite3.connect(self.db_path)) as db, db:
            # Serialize the availability check and subsequent writes across clients.
            db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            db.execute("""
                UPDATE stock_orders SET state = 'expired'
                WHERE state = 'held' AND order_id IN (
                    SELECT order_id FROM stock_picks JOIN stock_lots USING (lot_id)
                    WHERE expires_at <= ?
                )
            """, (now,))
            yield db, now

    def receive(self, lot_id, sku, qty, expires_at):
        _identifier(lot_id)
        _identifier(sku)
        _quantity(qty)
        if type(expires_at) not in (int, float) or not math.isfinite(expires_at):
            raise ValueError("expected a finite expiry timestamp")
        with self._operation() as (db, now):
            details = (sku, qty, expires_at)
            previous = db.execute(
                "SELECT sku, received, expires_at FROM stock_lots WHERE lot_id = ?", (lot_id,)
            ).fetchone()
            if previous == details:
                return
            if previous:
                raise ValueError("conflicting receipt")
            if expires_at <= now:
                raise ValueError("lot already expired")
            db.execute("INSERT INTO stock_lots VALUES (?, ?, ?, ?)", (lot_id, *details))

    @staticmethod
    def _lots(db, now, sku):
        # All three consumers (audit, available and reserve) use the same counts.
        rows = db.execute("""
            SELECT lot_id, received, expires_at, report IS NOT NULL,
                   SUM(CASE WHEN state = 'held' THEN units ELSE 0 END),
                   SUM(CASE WHEN state = 'shipped' THEN units ELSE 0 END)
            FROM stock_lots
            LEFT JOIN stock_recalls USING (lot_id)
            LEFT JOIN stock_picks USING (lot_id)
            LEFT JOIN stock_orders USING (order_id)
            WHERE sku = ?
            GROUP BY lot_id ORDER BY expires_at, lot_id
        """, (sku,))
        for lot, qty, expiry, recalled, held, shipped in rows:
            counts = dict(lot_id=lot, received=qty, held=held, shipped=shipped,
                          available=0, expired=0, recalled=0)
            bucket = "recalled" if recalled else "expired" if expiry <= now else "available"
            counts[bucket] = qty - held - shipped
            yield counts

    def audit(self, sku):
        _identifier(sku)
        with self._operation() as (db, now):
            return list(self._lots(db, now, sku))

    def available(self, sku):
        return sum(lot["available"] for lot in self.audit(sku))

    def reserve(self, order_id, items):
        _identifier(order_id)
        if not isinstance(items, dict) or not items:
            raise ValueError("expected a nonempty dict of items")
        for sku, qty in items.items():
            _identifier(sku)
            _quantity(qty)
        with self._operation() as (db, now):
            previous = db.execute(
                "SELECT items FROM stock_orders WHERE order_id = ?", (order_id,)
            ).fetchone()
            if previous:
                if json.loads(previous[0]) != items:
                    raise ValueError("conflicting order")
                return dict(db.execute(
                    "SELECT lot_id, units FROM stock_picks WHERE order_id = ?", (order_id,)
                ))

            picks = {}
            for sku, needed in items.items():
                for lot in self._lots(db, now, sku):
                    take = min(needed, lot["available"])
                    if take:
                        picks[lot["lot_id"]] = take
                        needed -= take
                    if not needed:
                        break
                if needed:
                    raise Shortage(sku)
            db.execute("INSERT INTO stock_orders VALUES (?, ?, 'held')",
                       (order_id, json.dumps(items)))
            db.executemany("INSERT INTO stock_picks VALUES (?, ?, ?)",
                           ((order_id, lot, qty) for lot, qty in picks.items()))
            return picks

    @staticmethod
    def _status(db, order_id):
        _identifier(order_id)
        row = db.execute(
            "SELECT state FROM stock_orders WHERE order_id = ?", (order_id,)
        ).fetchone()
        if not row:
            raise KeyError(order_id)
        return row[0]

    def status(self, order_id):
        with self._operation() as (db, _):
            return self._status(db, order_id)

    def _finish(self, order_id, target):
        with self._operation() as (db, _):
            state = self._status(db, order_id)
            if state == target:
                return
            if state != "held":
                raise ValueError("order already " + state)
            db.execute("UPDATE stock_orders SET state = ? WHERE order_id = ?", (target, order_id))

    def ship(self, order_id):
        self._finish(order_id, "shipped")

    def release(self, order_id):
        self._finish(order_id, "released")

    def recall(self, lot_id):
        _identifier(lot_id)
        with self._operation() as (db, _):
            row = db.execute("""
                SELECT report FROM stock_lots LEFT JOIN stock_recalls USING (lot_id)
                WHERE lot_id = ?
            """, (lot_id,)).fetchone()
            if not row:
                raise KeyError(lot_id)
            if row[0]:
                return json.loads(row[0])

            report = {"cancelled": [], "shipped": []}
            for order, state in db.execute("""
                SELECT order_id, state FROM stock_picks JOIN stock_orders USING (order_id)
                WHERE lot_id = ? AND state IN ('held', 'shipped') ORDER BY order_id
            """, (lot_id,)):
                report["cancelled" if state == "held" else "shipped"].append(order)
            db.executemany("UPDATE stock_orders SET state = 'recalled' WHERE order_id = ?",
                           ((order,) for order in report["cancelled"]))
            db.execute("INSERT INTO stock_recalls VALUES (?, ?)", (lot_id, json.dumps(report)))
            return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("db")
    commands = parser.add_subparsers(dest="command", required=True)
    receipt = commands.add_parser("receive")
    receipt.add_argument("lot")
    receipt.add_argument("sku")
    receipt.add_argument("qty", type=int)
    receipt.add_argument("expires_at", type=float)
    commands.add_parser("available").add_argument("sku")
    args = parser.parse_args()
    inv = Inventory(args.db)
    try:
        if args.command == "receive":
            inv.receive(args.lot, args.sku, args.qty, args.expires_at)
        else:
            print(inv.available(args.sku))
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
