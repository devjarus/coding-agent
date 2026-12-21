"""Deterministic follow-up properties. Run via upgrade.py --stress in the offline sandbox."""
import json
import os
import random
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from threading import Event

sys.path.insert(0, os.path.abspath('phase2'))
import billing
import outbox
import routes
import stock


def timetable(rng):
    # Enumerate every feasible journey in a small graph, including returns to a hub.
    legs = []
    for i in range(24):
        origin, destination = rng.sample('ABCD', 2)
        depart = rng.randrange(12) * 5
        legs.append(dict(id=str(i), origin=origin, destination=destination, depart=depart,
                         arrive=depart + rng.choice([3, 5, 10]), cost=rng.randrange(5),
                         capacity=rng.randint(1, 3)))
    blocked = [str(rng.randrange(len(legs)))]
    transfers = {s: rng.choice([0, 2, 5]) for s in 'ABC'}
    deadline, budget = rng.choice([30, 45, 80]), rng.randrange(3, 12)
    ready, weight, limit = rng.randrange(8), rng.randint(1, 2), rng.randint(1, 10)
    ranked = []

    def visit(station, arrival, cost, ids):
        if station == 'D':
            ranked.append((arrival, cost, len(ids), ids))
            return
        earliest = arrival + (transfers[station] if ids else 0)
        for leg in legs:
            if (leg['origin'] == station and leg['id'] not in blocked and leg['capacity'] >= weight
                    and leg['depart'] >= earliest and leg['arrive'] <= deadline and cost + leg['cost'] <= budget):
                visit(leg['destination'], leg['arrive'], cost + leg['cost'], ids + [leg['id']])

    visit('A', ready, 0, [])
    best = [dict(arrival=a, cost=c, ids=ids) for a, c, _, ids in sorted(ranked)[:limit]]
    args = (legs, 'A', 'D', ready, weight)
    options = dict(blocked=blocked, transfers=transfers, deadline=deadline, budget=budget)
    return (routes.plan(*args, **options) == (best[0] if best else None) and
            routes.alternatives(*args, limit=limit, **options) == best)


def refunds(rng):
    # Split a complete return into three shipments. Check every intermediate rounded amount.
    lines = [dict(sku=rng.choice('ABCD'), qty=rng.randint(1, 12),
                  unit_cents=rng.choice([0, 1, rng.randrange(10000), 2**53 + 1]))
             for _ in range(rng.randint(1, 7))]
    receipt = billing.invoice(lines, rng.randrange(500), tiers=[[0, rng.randrange(10001)]],
                              coupon_cents=rng.randrange(300), tax_bps=rng.randrange(10001), excluded=['A'])
    previous = [0] * len(lines)
    total = 0
    for batch in range(3):
        remaining = [line['qty'] - n for line, n in zip(lines, previous)]
        counts = remaining if batch == 2 else [rng.randint(0, n) for n in remaining]
        credit = billing.credit(receipt, counts, previous)
        for i, line in enumerate(receipt['lines']):
            qty = line['qty']
            for field in ('net_cents', 'tax_cents'):
                # Use quotient/remainder to avoid floating point even beyond 2**53.
                def cumulative(n):
                    whole, remainder = divmod(line[field] * n, qty)
                    return whole + int(2 * remainder >= qty)
                if credit['lines'][i][field] != cumulative(previous[i] + counts[i]) - cumulative(previous[i]):
                    return False
        shipping = receipt['shipping_cents'] if any(counts) and counts == remaining else 0
        if credit['shipping_cents'] != shipping:
            return False
        total += credit['total_cents']
        previous = [a + b for a, b in zip(previous, counts)]
    return total == receipt['total_cents']


def grade(check):
    failures = []
    for seed in range(1000):
        try:
            passed = check(random.Random(seed))
        except Exception:
            passed = False
        if not passed:
            failures.append(seed)
    return dict(passed=1000 - len(failures), first_failures=failures[:3])


def malformed(module, *args):
    proc = subprocess.run([sys.executable, '-IB', 'phase2/' + module + '.py', *args],
                          input=b'[' * 2000, capture_output=True, timeout=5)
    return proc.returncode == 2 and not proc.stdout and proc.stderr and b'Traceback' not in proc.stderr


def priority(folder):
    queue = outbox.Outbox(os.path.join(folder, 'large.db'), clock=lambda: 100)
    queue.put('low', {}, priority=2**63)
    queue.put('high', {}, priority=2**63 + 1)
    return queue.claim('worker')['key'] == 'high'


def inventory(folder):
    # One unit expires at 101. Two more arrive at 102. Three can never coexist.
    sampled, arrived, ready = Event(), Event(), Event()
    database = os.path.join(folder, 'race.db')

    def pause_after_sample():
        if ready.is_set():
            sampled.set()
            arrived.wait(timeout=0.5)  # A writer may correctly be blocked by a read transaction.
        return 100

    def add_lot():
        writer = stock.Inventory(database, clock=lambda: 102)
        ready.set()
        if not sampled.wait(timeout=3):
            raise RuntimeError('missing clock sample')
        writer.receive('new', 'tea', 2, 200)
        arrived.set()

    stock.Inventory(database, clock=lambda: 99).receive('old', 'tea', 1, 101)
    reader = stock.Inventory(database, clock=pause_after_sample)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(add_lot)
        if not ready.wait(timeout=3):
            return False
        count = reader.available('tea')
        future.result(timeout=5)
    return count in (1, 2) and stock.Inventory(database, clock=lambda: 103).available('tea') == 2


def boundaries():
    results = {}
    for name, check in [('billing_cli', lambda _: malformed('billing', 'invoice')),
                        ('routes_cli', lambda _: malformed('routes')),
                        ('queue_priority', priority), ('stock_read', inventory)]:
        try:
            with tempfile.TemporaryDirectory(dir='.') as folder:
                results[name] = bool(check(folder))
        except Exception:
            results[name] = False
    return results


if __name__ == '__main__':
    print('@@stress@@' + json.dumps(dict(routes=grade(timetable), refunds=grade(refunds),
                                         boundaries=boundaries())))
