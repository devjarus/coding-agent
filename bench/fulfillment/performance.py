"""Measure phase-two API latency in the offline sandbox, excluding setup and grading."""
import json
import os
import sys
from statistics import median
from time import perf_counter_ns

sys.path.insert(0, os.path.abspath('phase2'))
import billing
import routes

WARMUPS, SAMPLES = 3, 11


def measure(call, expected):
    samples = []
    for _ in range(WARMUPS + SAMPLES):
        start = perf_counter_ns()
        value = call()
        samples.append(perf_counter_ns() - start)
        if value != expected:
            raise ValueError('incorrect result from ' + call.__name__)
    return median(samples[WARMUPS:]) / 1_000_000


def rank_routes():
    legs = []
    for hub in range(12):
        for i in range(16):
            legs.append(dict(id=f'in{hub}-{i}', origin='A', destination=f'H{hub}',
                             depart=10+i, arrive=30+i, cost=200+16*i, capacity=10))
            legs.append(dict(id=f'out{hub}-{i}', origin=f'H{hub}', destination='B',
                             depart=65+i, arrive=90+i, cost=100+hub, capacity=10))

    def quote():
        return routes.alternatives(legs, 'A', 'B', 10, 5, limit=5, blocked=['out0-0'],
                                   transfers={'H1': 40}, deadline=100, budget=375)

    # H0 loses its first departure. H1 cannot make the first connection.
    # Each later inbound costs 16 more, exceeding any difference between hubs.
    expected = [dict(ids=[f'in{h}-0', f'out{h}-0'], arrival=90, cost=300+h) for h in range(2, 7)]
    return measure(quote, expected)


def price_and_return():
    lines, priced, returned = [], [], []
    for i in range(120):
        m = i % 20 + 1
        sku = f'item-{i}'
        lines.append(dict(sku=sku, qty=4, unit_cents=100*m))
        # Exact 10% tier, proportional coupon and 10% tax.
        priced.append(dict(lines[-1], gross_cents=400*m, tier_cents=40*m, coupon_cents=20*m,
                           net_cents=340*m, tax_cents=34*m, total_cents=374*m))
        # Return the second unit. The first unit already received any half-cent.
        tax = 34*m // 4
        returned.append(dict(sku=sku, qty=1, net_cents=85*m, tax_cents=tax, total_cents=85*m+tax))

    def summary(rows, shipping, *extra):
        fields = ('net_cents', 'tax_cents', 'total_cents', *extra)
        totals = {k: sum(row[k] for row in rows) for k in fields}
        totals['total_cents'] += shipping
        return dict(totals, lines=rows, shipping_cents=shipping)

    invoice = summary(priced, 500, 'gross_cents', 'tier_cents', 'coupon_cents')
    counts, previous = [1] * len(lines), [1] * len(lines)
    tiers = [[10000, 1000], [0, 500]]

    def checkout():
        receipt = billing.invoice(lines, shipping_cents=500, tiers=tiers,
                                  coupon_cents=invoice['coupon_cents'], tax_bps=1000)
        return receipt, billing.credit(receipt, counts, previous)

    return measure(checkout, (invoice, summary(returned, 0)))


if __name__ == '__main__':
    print('@@performance@@' + json.dumps(dict(routes_ms=rank_routes(), billing_ms=price_and_return())))
