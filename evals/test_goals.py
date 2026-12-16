"""Exercise the optional product index without Git, agents or network calls."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/goals.py'
PRODUCT = b'# Product\n\n## backlog\n### Later\nDo this next.\n'


class Goals(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = Path(temp.name).resolve() / '.coding-agent'
        self.state.mkdir()
        self.path = self.state / 'product.md'
        self.path.write_bytes(PRODUCT)

    def invoke(self, *args, fail=False):
        result = subprocess.run([sys.executable, '-I', SCRIPT, self.state, *args],
                                text=True, capture_output=True, timeout=5)
        self.assertEqual(result.returncode == 0, not fail, (args, result.stdout, result.stderr))
        self.assertNotIn('Traceback', result.stderr)
        return result.stdout

    def create(self, key, *args, outcome='Support JSON and CSV'):
        return self.invoke('set', key, '--outcome', outcome, '--success', 'Both round-trip',
                           '--next', 'Collect samples', *args)

    def test_read_only_commands_and_absent_state(self):
        self.path.unlink()
        self.state.rmdir()
        self.assertEqual(self.invoke('summary'), '')
        self.assertIn('No goals', self.invoke('list'))
        self.invoke('check', 'unknown', fail=True)
        self.assertFalse(self.state.exists())
        self.state.mkdir()
        self.path.write_bytes(PRODUCT)
        self.create('g1')
        before = self.path.stat()
        self.invoke('check', 'g1', 'sample')
        self.invoke('list')
        self.invoke('summary', 'g1')
        self.assertEqual(self.path.stat().st_ino, before.st_ino)
        self.assertEqual(self.path.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertNotIn('sample=', self.path.read_text())

    def test_new_success_criteria_require_a_fresh_completion(self):
        self.create('data', '--status', 'done', '--progress', 'Both verified')
        self.create('report', '--depends', 'data')
        self.invoke('set', 'data', '--success', 'Include TSV', fail=True)
        self.invoke('set', 'data', '--status', 'open', '--success', 'Include TSV')
        self.invoke('check', 'report', fail=True)
        self.invoke('set', 'data', '--status', 'done', fail=True)

    def test_partial_updates_keep_other_sections_and_features(self):
        prefix = b'# Product\r\n\r\n## vision\r\nGive the user control.\r\n'
        self.path.write_bytes(prefix + b'## goals\r\n' + PRODUCT[11:])
        self.create('g1', '--progress', 'CSV works')
        self.invoke('link', 'g1', 'csv')
        self.invoke('closed', 'g1', 'csv', 'shipped')
        self.invoke('closed', 'g1', 'csv', 'shipped')
        self.invoke('link', 'g1', 'json')
        self.invoke('set', 'g1', '--priority', '1', '--next', 'Collect JSON cases')
        output = self.invoke('list')
        for fragment in ('P1 · open', 'Both round-trip', 'Collect JSON cases', 'CSV works',
                         'csv (shipped)', 'json (linked)'):
            self.assertIn(fragment, output)
        self.assertNotIn('Collect samples', output)
        self.assertTrue(self.path.read_bytes().startswith(prefix))
        self.assertTrue(self.path.read_bytes().endswith(PRODUCT[11:]))
        self.assertEqual(list(self.state.iterdir()), [self.path])
        self.invoke('set', 'g1', '--status', 'done', fail=True)
        self.invoke('closed', 'g1', 'json', 'shipped')
        self.invoke('set', 'g1', '--status', 'done', '--progress', 'Both formats passed')
        self.assertIn('P1 · done', self.invoke('list'))
        self.invoke('check', 'g1', fail=True)

    def test_priority_dependencies_and_steering(self):
        self.create('data', '--priority', '5')
        self.create('query', '--priority', '1', '--depends', 'data')
        self.create('other', '--priority', '2')
        self.assertIn('Suggested other', self.invoke('list'))
        self.assertIn('blocked by data', self.invoke('summary'))
        self.invoke('check', 'query', fail=True)
        self.invoke('link', 'query', 'endpoint', fail=True)
        self.invoke('set', 'other', '--status', 'paused')
        self.assertIn('Suggested data', self.invoke('summary'))
        self.invoke('set', 'data', '--status', 'cancelled')
        self.assertNotIn('Suggested', self.invoke('list'))
        self.invoke('set', 'data', '--status', 'done', fail=True)
        self.invoke('set', 'data', '--status', 'done', '--progress', 'Verified stored records')
        self.assertIn('Suggested query', self.invoke('summary'))
        self.invoke('check', 'query')
        self.invoke('set', 'query', '--depends', '')
        self.assertNotIn('depends:', self.invoke('list'))

    def test_interrupt_cancel_and_close(self):
        self.create('one')
        self.create('two')
        self.invoke('link', 'one', 'draft')
        self.invoke('link', 'two', 'draft', fail=True)
        self.invoke('check', 'two', 'draft', fail=True)
        self.invoke('set', 'one', '--status', 'cancelled')
        self.invoke('closed', 'one', 'draft', 'shipped', fail=True)
        self.invoke('closed', 'one', 'draft', 'abandoned')
        self.invoke('closed', 'one', 'draft', 'superseded', fail=True)
        self.invoke('link', 'two', 'fix')
        self.invoke('closed', 'two', 'fix', 'superseded')
        output = self.invoke('list')
        self.assertIn('draft (abandoned)', output)
        self.assertIn('fix (superseded)', output)
        self.assertIn('Suggested two', output)

    def test_linked_preflight_and_interrupted_close(self):
        self.create('one')
        self.create('two')
        current = self.state / 'CURRENT'
        current.write_text('draft\nfix\n')
        self.invoke('check', 'one', 'draft')
        self.invoke('linked', 'one', 'draft', fail=True)
        self.invoke('link', 'one', 'draft')
        self.invoke('link', 'two', 'fix')
        before = self.path.stat()
        self.invoke('linked', 'two', 'fix')
        self.invoke('linked', 'one', 'fix', fail=True)
        output = self.invoke('list')
        self.assertIn('draft (interrupted)', output)
        self.assertIn('fix (active)', output)
        self.assertEqual(output.count('(active)'), 1)
        self.assertEqual(self.path.stat().st_ino, before.st_ino)
        self.assertEqual(self.path.stat().st_mtime_ns, before.st_mtime_ns)
        self.invoke('set', 'two', '--depends', 'one')
        self.invoke('linked', 'two', 'fix', fail=True)
        self.invoke('set', 'two', '--depends', '')
        self.invoke('closed', 'two', 'fix', 'shipped')
        self.invoke('linked', 'two', 'fix')
        current.write_text('draft\n')
        self.invoke('linked', 'two', 'fix', fail=True)
        self.assertIn('draft (active)', self.invoke('list'))
        current.write_text('draft\nfix\n')
        self.invoke('set', 'two', '--status', 'cancelled')
        self.invoke('linked', 'two', 'fix', fail=True)
        self.invoke('set', 'two', '--status', 'done', '--progress', 'Completed')
        self.invoke('linked', 'two', 'fix', fail=True)
        current.unlink()
        current.symlink_to(self.path)
        self.invoke('list', fail=True)

    def test_bad_edits_leave_product_intact(self):
        self.create('a')
        self.create('b', '--depends', 'a')
        self.create('c', '--depends', 'a,b')
        before = self.path.read_bytes()
        for args in [('set', 'a', '--depends', 'c'), ('set', 'a', '--depends', 'a'),
                     ('set', 'a', '--depends', 'missing'), ('set', 'd', '--outcome', 'incomplete'),
                     ('set', 'a', '--next', 'broken\n## backlog'), ('set', 'a', '--next', 'hidden <!--'),
                     ('set', 'a', '--status', 'running'), ('set', 'a', '--priority', '0'),
                     ('set', 'a', '--success', '  '), ('check', 'a', ''), ('link', 'a', '../file'),
                     ('link', 'a', 'bad feature'), ('link', '../file', 'good')]:
            with self.subTest(args=args):
                self.invoke(*args, fail=True)
                self.assertEqual(self.path.read_bytes(), before)
        for suffix in ('## goals\n', '### a\n', 'user notes\n', 'priority: 9\n'):
            self.path.write_bytes(before + suffix.encode())
            self.invoke('set', 'a', '--next', 'Edit', fail=True)
            self.assertEqual(self.path.read_bytes(), before + suffix.encode())

    def test_symlink_rejected(self):
        real = self.path.rename(self.state.parent / 'other.md')
        self.path.symlink_to(real)
        self.invoke('list', fail=True)
        self.invoke('set', 'a', '--outcome', 'X', '--success', 'Y', '--next', 'Z', fail=True)
        self.path.unlink()
        real.rename(self.path)
        folder = self.state.rename(self.state.parent / 'other')
        self.state.symlink_to(folder)
        self.invoke('set', 'a', '--outcome', 'X', '--success', 'Y', '--next', 'Z', fail=True)
        self.assertEqual((folder / 'product.md').read_bytes(), PRODUCT)

    def test_bounded_restart_prioritizes_active_and_ready(self):
        for i in range(6):
            self.create(f'g{i}', '--priority', str(i + 1), outcome='測定' * 80)
        self.invoke('set', 'g5', '--status', 'paused')
        output = self.invoke('summary', 'g5')
        self.assertLessEqual(len(output.encode()), 1200)
        self.assertTrue(output.startswith('Current goal g5 · P6 · paused'))
        self.assertIn('Suggested g0', output)
        self.assertIn('More in product.md', output)
        self.assertNotIn('�', output)


if __name__ == '__main__':
    unittest.main()
