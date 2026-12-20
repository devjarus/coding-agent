"""No-model calibration. The only code run outside isolation is a trusted fixture."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import worker_grade as grader
import booking_check


def reference():
    package = grader.BOOKING / 'reference/booking'
    files = {'booking/' + name: (package / name).read_bytes() for name in ('__init__.py', '__main__.py')}
    def test(seats):
        return f"""
import unittest
from booking import BookingSystem
class Booking(unittest.TestCase):
    def test_hold(self):
        system = BookingSystem(':memory:')
        system.create_event('e', 'Tour', 10)
        system.hold('e', 'a', {seats}, 'key')
        self.assertEqual(system.available('e'), {10 - seats})
""".encode()

    # The checked-in reference implements phase 2. Revert its group limit for phase 1.
    prior = {k: v.replace(b'MAX_SEATS = 8', b'MAX_SEATS = 6') for k, v in files.items()}
    prior['test_booking.py'] = test(6)
    files['test_booking.py'] = test(8)
    return prior, files


class BookingGrade(unittest.TestCase):
    def test_behavior_probe_requires_an_assertion_and_preserved_state(self):
        # Run only the checked-in reference here. Live snapshots require the offline sandbox.
        def trusted_probe(root, phase, arg):
            code = booking_check.MUTATION if arg in ('yes', 'no') else booking_check.PROBE
            output = subprocess.check_output([sys.executable, '-IB', '-c', code, phase, arg],
                                             cwd=root, text=True, stderr=subprocess.PIPE)
            return json.loads(output.rsplit('@@probe@@', 1)[1])

        with patch.object(booking_check, 'isolated_check', trusted_probe):
            self.assertTrue(booking_check.probe('--reference')['ok'])
            first, second = reference()
            # A working import and an unrelated passing suite miss the refund fault.
            self.assertFalse(booking_check.detects(second, 'phase2'))
            first['test_booking.py'] = b'import missing_booking_module'
            self.assertFalse(booking_check.detects(first, 'phase1'))
            second['booking/__init__.py'] += b'\nBookingSystem.waitlist = lambda self, event: []\n'
            with patch('test_booking_grade.reference', return_value=(first, second)):
                broken = booking_check.probe('--reference')
                self.assertFalse(broken['ok'])
                self.assertFalse(broken['phase2']['checks']['waitlist'])

    def trusted(self, root, mode, *args):
        self.assertEqual((root / 'hidden').exists(), mode == 'hidden')
        if mode == 'hidden':
            self.assertFalse(list((root / 'app').glob('test_*.py')))
            cmd = ['score.py', '.', 'app', *args]
        else:
            self.assertEqual(mode, 'booking-unit')
            cmd = ['-c', grader.BOOKING_UNIT]
        return subprocess.check_output([sys.executable, '-IB', *cmd], cwd=root,
                                       text=True, stderr=subprocess.PIPE, env=dict(os.environ, TMPDIR=str(root)))

    def test_reference_and_rollbacks(self):
        first, second = reference()
        with patch.object(grader, 'isolated', self.trusted):
            for phase, files, previous, count in [('phase1.md', first, {}, 16), ('phase2.md', second, first, 26)]:
                with self.subTest(phase=phase):
                    score = grader.grade_booking(files, phase, previous)
                    self.assertEqual((score['passed'], score['total']), (count, count))
                    self.assertTrue(score['unit_green'])
                    self.assertEqual(score['detected_regressions'], ['booking'])
            stale = grader.grade_booking(first, 'phase2.md', first)
            self.assertLess(stale['passed'], stale['total'])
            self.assertTrue(stale['unit_green'])
            self.assertEqual(stale['detected_regressions'], [])

    def test_suite_must_pass_and_exercise_the_change(self):
        first, second = reference()
        header = b'import unittest\nclass Tests(unittest.TestCase):\n    def test_case(self): '
        with patch.object(grader, 'isolated', self.trusted), \
                patch.object(grader, '_hidden', lambda files, phase, task, unit: unit):
            for body, green in [(None, False), (b'', False), (header + b'self.skipTest("skip")', False),
                                (header + b'self.fail()', False), (header + b'pass', True)]:
                with self.subTest(body=body):
                    second.pop('test_booking.py', None)
                    if body is not None:
                        second['test_booking.py'] = body
                    score = grader.grade_booking(second, 'phase2.md', first)
                    self.assertEqual(score, dict(unit_green=green, detected_regressions=[]))

    def test_path_scope_and_receipt_replay(self):
        for good in ('.gitignore', 'booking/__main__.py', 'booking/store.py', 'test_api.py'):
            self.assertTrue(grader.valid_booking_path(good))
        for bad in ('/test_x.py', 'booking/../outside.py', 'booking//db.py', 'test_../x.py',
                    '.git/config', 'exports.py', 'booking/pkg/foo.py', 'test_x.py\n'):
            with self.subTest(bad=bad):
                for current, prior in [({bad: b''}, {}), ({}, {bad: b''})]:
                    with self.assertRaises(ValueError):
                        grader.grade_booking(current, 'phase2.md', prior)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(['git', 'init', '-q', '--template='], check=True, cwd=root)
            state = root / '.coding-agent/sample'
            state.mkdir(parents=True)
            (state.parent / 'CURRENT').write_text('sample\n')
            intent = 'tiers: unit\ntest-command-unit: ' + grader.UNIT_COMMAND + '\n'
            (state / 'ledger.md').write_text('## intent\n' + intent)
            files = {'booking/db.py': b'# fixture'}
            sha = lambda b: hashlib.sha256(b).hexdigest()
            entry = dict(kind='test', tier='unit', cmd=grader.UNIT_COMMAND, exit=0,
                         tree_sha=sha(('000 ' + sha(files['booking/db.py']) + '  booking/db.py\n').encode()),
                         intent_sha=sha(intent.encode()))
            (state / 'evidence.jsonl').write_text(json.dumps(entry, separators=(',', ':')) + '\n')
            args = (root, files, root / '.git')
            self.assertEqual(grader.pipeline_receipts(*args), (None, 'unknown'))
            self.assertEqual(grader.pipeline_receipts(*args, task=grader.BOOKING), (entry['intent_sha'], 'block'))
            files['booking/db.py'] = b'# changed'
            self.assertIsNone(grader.pipeline_receipts(*args, task=grader.BOOKING)[0])


if __name__ == '__main__':
    unittest.main()
