"""Calibrate latency probes against trusted reference modules and deliberate faults."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


TASK = Path(__file__).resolve().parent / 'fulfillment'


class Performance(unittest.TestCase):
    def probe(self, change=None, prefix=''):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'phase2'
            shutil.copytree(TASK / 'reference', target)
            if change:
                filename, code = change
                with (target / filename).open('a') as f:
                    f.write('\n' + code)
            script = (TASK / 'performance.py').read_text()
            return subprocess.run([sys.executable, '-IB', '-c', prefix + script], cwd=tmp,
                                  text=True, capture_output=True, timeout=15)

    def test_reference_discards_warmups_and_reports_median_ms(self):
        # Per workload, three slow warmups then eleven samples from 1 to 11 ms.
        prefix = '''import time
ticks = iter(t for ms in ([99, 99, 99] + list(range(1, 12))) * 2 for t in (0, ms*1000000))
time.perf_counter_ns = lambda: next(ticks)
'''
        proc = self.probe(prefix=prefix)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout.split('@@performance@@')[1]),
                         {'routes_ms': 6.0, 'billing_ms': 6.0})

    def test_incorrect_results_cannot_earn_a_time(self):
        for change in [('routes.py', 'alternatives = lambda *a, **kw: []'),
                       ('billing.py', '''
real_credit = credit
calls = 0
def credit(*args, **kwargs):
    global calls
    calls += 1
    result = real_credit(*args, **kwargs)
    if calls == 14:
        result['lines'][-1]['tax_cents'] += 1
    return result
''')]:
            with self.subTest(module=change[0]):
                proc = self.probe(change)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn('incorrect result', proc.stderr)
                self.assertNotIn('@@performance@@', proc.stdout)


if __name__ == '__main__':
    unittest.main()
