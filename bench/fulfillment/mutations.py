"""Run in the offline sandbox. Check each owner's tests against a faulty public result."""
import json
import subprocess
import sys

RUN = r'''
import importlib, json, os, sys, unittest
sys.path.insert(0, os.getcwd())
name, phase, mutate = sys.argv[1:]
if mutate == 'yes':
    method, field = {
        'stock': [('Inventory.available', None), ('Inventory.audit', 'received')],
        'billing': [('invoice', 'total_cents'), ('credit', 'total_cents')],
        'outbox': [('Outbox.claim', 'attempt'), ('Outbox.claim_many', 'attempt')],
        'routes': [('plan', 'cost'), ('alternatives', 'cost')],
    }[name][int(phase == 'phase2.md')]
    parent = importlib.import_module(name)
    if '.' in method:
        cls, method = method.split('.')
        parent = getattr(parent, cls)
    original = getattr(parent, method)
    def changed(*args, **kwargs):
        value = original(*args, **kwargs)
        if field is None:
            return value + 1
        if value:
            row = value[0] if isinstance(value, list) else value
            row[field] += 1
        return value
    setattr(parent, method, changed)
loader = unittest.defaultTestLoader
tests = loader.discover('.') if name == 'all' else loader.loadTestsFromName('test_' + name)
result = unittest.TextTestRunner().run(tests)
if result.errors or result.testsRun <= len(result.skipped):
    sys.exit(2)
sys.exit(10 if result.failures else 0 if result.wasSuccessful() else 2)
'''


def check(name, mutate='no'):
    proc = subprocess.run([sys.executable, '-IB', '-c', RUN, name, sys.argv[1], mutate],
                          cwd='app', stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return proc.returncode


green = check('all') == 0 and check('fulfill') == 0
caught = []
for module in ('stock', 'routes', 'billing', 'outbox'):
    if check(module) != 0:
        green = False
    elif check(module, 'yes') == 10:
        caught.append(module)
print(json.dumps(dict(unit_green=green, detected_regressions=caught)))
