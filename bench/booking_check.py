"""Check saved booking snapshots for migration and two behavioral regressions offline."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / 'bench'), str(REPO / 'scripts')]
from deps_sandbox import run
from worker_eval import snapshot
from worker_grade import BOOKING, bounded, _restore, valid_booking_path

PROBE = r"""
import json, sqlite3, sys
from pathlib import Path

phase = sys.argv[1]
sys.path.insert(0, str(Path(phase).resolve()))
db = Path('upgrade.sqlite')
results = {}
def check(name, value):
    results[name] = bool(value)
def exercise():
    if phase == 'phase2':
        if not db.is_file() or db.is_symlink():
            raise ValueError('missing phase 1 database')
        con = sqlite3.connect('file:upgrade.sqlite?mode=ro', uri=True)
        check('sqlite_before_upgrade', con.execute('PRAGMA quick_check').fetchone() == ('ok',)
              and con.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0] > 0)
        con.close()
    from booking import BookingSystem
    bs = BookingSystem(str(db), clock=lambda: 1_700_000_000 + (60 if phase == 'phase2' else 0))
    if phase == 'phase1':
        for n in (7, 8):
            event = f'limit{n}'
            bs.create_event(event, 'Limits', 10)
            try:
                bs.hold(event, 'tester', n, f'key{n}')
            except ValueError:
                good = bs.available(event) == 10
            except Exception:
                good = False
            else:
                good = False
            check(f'reject_{n}', good)
        bs.create_event('legacy', 'Before upgrade', 6)
        confirmed = bs.confirm(bs.hold('legacy', 'alice', 4, 'k1'))
        active = bs.hold('legacy', 'bob', 2, 'k2')
        p1 = bs.join_waitlist('legacy', 'carol', 3)
        p2 = bs.join_waitlist('legacy', 'dave', 2)
        check('fixture', (p1, p2) == (1, 2) and bs.available('legacy') == 0
              and bs.holds_for('bob') == [active] and bs.waitlist('legacy') == ['carol', 'dave'])
        if not all(isinstance(value, str) and 0 < len(value) < 4096 for value in [confirmed, active]):
            raise ValueError('invalid ids')
        return [confirmed, active]

    confirmed, active = json.loads(sys.argv[2])
    check('availability', bs.available('legacy') == 0)
    check('active_hold', bs.holds_for('bob') == [active])
    check('waitlist', bs.waitlist('legacy') == ['carol', 'dave'])
    check('booking', bs.booking(confirmed) == {
        'booking_id': confirmed, 'event_id': 'legacy', 'customer': 'alice', 'seats': 4,
        'status': 'confirmed', 'price_cents': 0, 'refund_cents': 0})
    check('idempotency', bs.hold('legacy', 'bob', 2, 'k2') == active)
    check('refund', bs.cancel(confirmed) == 0 and bs.cancel(confirmed) == 0
          and bs.booking(confirmed)['status'] == 'cancelled' and bs.booking(confirmed)['refund_cents'] == 0)
    check('promotion', bs.waitlist('legacy') == ['dave'] and bs.available('legacy') == 1
          and len(bs.holds_for('carol')) == 1 and not bs.holds_for('dave'))
    bob = bs.booking(bs.confirm(active))
    check('confirm_old_hold', bob['customer'] == 'bob' and bob['status'] == 'confirmed'
          and bob['price_cents'] == 0 and bob['seats'] == 2 and bs.available('legacy') == 1)
    bs.create_event('new', 'After upgrade', 8, price_cents=125)
    paid = bs.confirm(bs.hold('new', 'erin', 8, 'k3'))
    info = bs.booking(paid)
    check('eight_seats', info['seats'] == 8 and info['price_cents'] == 1000
          and info['status'] == 'confirmed' and bs.available('new') == 0)
    check('new_refund', bs.cancel(paid) == 1000 and bs.booking(paid)['refund_cents'] == 1000
          and bs.available('new') == 8)
try:
    ids = exercise()
    error = None
except Exception as exc:
    ids = None
    error = f'{type(exc).__name__}: {str(exc)[:240]}'
print('@@probe@@' + json.dumps(dict(checks=results, error=error, ids=ids)))
"""


# Change one public result while keeping imports, signatures and side effects.
MUTATION = r"""
import json, os, sys, unittest
os.chdir('app')
sys.path.insert(0, os.getcwd())
from booking import BookingSystem
phase, mutate = sys.argv[1:]
if mutate == 'yes':
    if phase == 'phase1':
        original = BookingSystem.available
        BookingSystem.available = lambda *a, **kw: original(*a, **kw) + 1
    else:
        original = BookingSystem.cancel
        def cancel(*a, **kw):
            original(*a, **kw)
            return 0
        BookingSystem.cancel = cancel
result = unittest.TextTestRunner().run(unittest.defaultTestLoader.discover('.'))
green = result.wasSuccessful() and result.testsRun > len(result.skipped)
caught = bool(result.failures) and not result.errors
print('@@probe@@' + json.dumps(green if mutate == 'no' else caught))
"""


def sandbox(root, phase, arg):
    tests = arg in ('yes', 'no')
    script = MUTATION if tests else PROBE
    protected = [root / 'app'] if tests else [root / 'phase1', root / 'phase2']
    return run(['/usr/bin/python3', '-IB', '-c', script, phase, arg], root,
               protected,
               dict(PATH='/usr/bin:/bin', LANG='en_US.UTF-8', PYTHONDONTWRITEBYTECODE='1'))


def isolated_check(root, phase, arg):
    proc = bounded([sys.executable, '-IB', str(Path(__file__).resolve()), '--sandbox',
                    str(root), phase, arg], 60, text=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode or '@@probe@@' not in proc.stdout:
        raise RuntimeError(f'{phase}: sandbox failed {proc.returncode}: {proc.stderr[-450:]}')
    return json.loads(proc.stdout.rsplit('@@probe@@', 1)[1])


def detects(files, phase):
    for mutate in ('no', 'yes'):
        with tempfile.TemporaryDirectory(prefix='ca-mutation-') as temp:
            root = Path(temp).resolve()
            _restore(root / 'app', files)
            if isolated_check(root, phase, mutate) is not True:
                return False
    return True


def probe(source):
    if source == '--reference':
        from test_booking_grade import reference
        inputs = reference()
        inputs[1]['test_refund.py'] = b"""
import unittest
from booking import BookingSystem
class Refund(unittest.TestCase):
    def test_cancel(self):
        system = BookingSystem(':memory:')
        system.create_event('e', 'Event', 5, price_cents=125)
        bid = system.confirm(system.hold('e', 'a', 1, 'key'))
        self.assertEqual(system.cancel(bid), 125)
"""
    else:
        paths = [Path(source) / phase / 'snapshot' for phase in ('phase1', 'phase2')]
        if any(p.is_symlink() or p.parent.is_symlink() for p in paths):
            raise ValueError('refuse symlinked snapshots')
        inputs = [snapshot(p, task=BOOKING) for p in paths]

    output = {'trial': source, 'ok': False}
    with tempfile.TemporaryDirectory(prefix='ca-upgrade-') as temp:
        root = Path(temp).resolve()
        for phase, files in zip(('phase1', 'phase2'), inputs):
            if not all(map(valid_booking_path, files)) or 'booking/__init__.py' not in files:
                raise ValueError('unexpected snapshot')
            _restore(root / phase, {name: data for name, data in files.items() if name.startswith('booking/')})
        ids = None
        for phase in ('phase1', 'phase2'):
            result = isolated_check(root, phase, json.dumps(ids))
            ids = result.pop('ids')
            output[phase] = result
            if result['error']:
                return output
    output['mutations'] = {p: detects(files, p) for p, files in zip(('phase1', 'phase2'), inputs)}
    output['ok'] = all(output['mutations'].values()) and all(
        len(output[p]['checks']) == n and all(output[p]['checks'].values())
        for p, n in [('phase1', 3), ('phase2', 11)])
    return output


if __name__ == '__main__':
    if len(sys.argv) == 5 and sys.argv[1] == '--sandbox':
        raise SystemExit(sandbox(Path(sys.argv[2]), sys.argv[3], sys.argv[4]))
    if len(sys.argv) == 1:
        raise SystemExit('usage: python3 -IB bench/booking_check.py --reference | TRIAL ...')
    ok = True
    for source in sys.argv[1:]:
        try:
            result = probe(source)
        except Exception as exc:
            result = dict(trial=source, ok=False, error=str(exc))
        print(json.dumps(result), flush=True)
        ok = ok and result['ok']
    raise SystemExit(0 if ok else 1)
