"""Probe integration decisions in a staged phase2 snapshot in the offline sandbox."""
import ast
from copy import deepcopy
import importlib
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path('phase2').resolve()
sys.path.insert(0, str(ROOT))
import billing
import outbox
import routes
import stock


def component_boundaries():
    # Check direct imports, including imports nested inside functions.
    components = {'billing', 'outbox', 'routes', 'stock'}
    for name in components:
        forbidden = (components - {name}) | {'fulfill'}
        tree = ast.parse((ROOT / (name + '.py')).read_bytes())
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                module = getattr(node, 'module', None)
                names = [module] if module else [alias.name for alias in node.names]
                if any(n.split('.')[0] in forbidden for n in names):
                    return False
    return True


def request():
    return dict(id='sale', origin='A', destination='B', ready_at=0, weight=1,
                lines=[dict(sku='tea', qty=1, unit_cents=p) for p in (50, 30)],
                legs=[dict(id=key, origin='A', destination='B', depart=0,
                           arrive=t, cost=cost, capacity=1)
                      for key, t, cost in [('fast', 10, 3), ('slow', 20, 17)]])


def integration():
    # Import after substituting policy so both module and direct imports work.
    sys.modules.pop('fulfill', None)
    return importlib.import_module('fulfill')


def route_policy(inv, queue):
    alternative = dict(ids=['slow'], arrival=20, cost=17)
    with patch.object(routes, 'plan', return_value=deepcopy(alternative)) as quote:
        result = integration().place(inv, queue, request())
    return (quote.called and result['route'] == alternative and result['total_cents'] == 97
            and queue.claim('courier')['payload'] == result)


def billing_policy(inv, queue):
    original = billing.invoice
    inputs = []

    def discounted(lines, shipping_cents=0, **options):
        inputs.append((deepcopy(lines), shipping_cents))
        options['coupon_cents'] = 1
        return original(lines, shipping_cents, **options)

    with patch.object(billing, 'invoice', discounted):
        result = integration().place(inv, queue, request())
    return ((request()['lines'], 3) in inputs and result['total_cents'] == 82
            and queue.claim('courier')['payload'] == result)


def budget_before_writes(inv, queue):
    # Even a compensated reservation would briefly withhold stock from other orders.
    with patch.object(stock.Inventory, 'reserve', side_effect=AssertionError) as reserve, \
            patch.object(outbox.Outbox, 'put', side_effect=AssertionError) as publish:
        service = integration()
        try:
            service.place(inv, queue, dict(request(), max_total_cents=82))
        except service.OverBudget:
            return not reserve.called and not publish.called
    return False


def retry_preserves_hold(inv, queue):
    service = integration()
    receipt = service.place(inv, queue, request())
    # Either replay the receipt locally or propagate a repeat publication failure.
    failure = OSError('publisher unavailable')
    with patch.object(outbox.Outbox, 'put', side_effect=failure) as publish:
        try:
            if service.place(inv, queue, request()) != receipt or publish.called:
                return False
        except OSError as error:
            if error is not failure:
                return False
    return (inv.status('sale') == 'held' and inv.available('tea') == 3
            and sum(queue.stats().values()) == 1 and queue.claim('courier')['payload'] == receipt)


def check(probe):
    with tempfile.TemporaryDirectory(dir='.') as folder:
        directory = Path(folder)
        clock = lambda: 100
        inv = stock.Inventory(str(directory / 'lots.db'), clock=clock)
        queue = outbox.Outbox(str(directory / 'queue.db'), clock=clock)
        inv.receive('lot', 'tea', 5, 200)
        try:
            return bool(probe(inv, queue))
        except Exception:
            return False


if __name__ == '__main__':
    scores = dict(component_boundaries=component_boundaries())
    for probe in (route_policy, billing_policy, budget_before_writes, retry_preserves_hold):
        scores[probe.__name__] = check(probe)
    print('@@judgment@@' + json.dumps(scores))
