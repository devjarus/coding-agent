"""Offline calibration of the Codex runner. Never starts an agent."""
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import codex


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.env = patch.dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_snapshot_and_authority(self):
        project, prompt = codex.prepare('parallel', self.root)
        self.assertNotIn('You may commit', prompt)
        self.assertIn('Do not commit.', prompt)
        self.assertEqual({p.name for p in project.iterdir()}, {'.git', 'loans.py', 'report.py'})
        self.assertFalse((self.root / 'plugin' / 'bench').exists())
        self.assertIn('due < today', (project / 'loans.py').read_text())

    def test_incomplete_session(self):
        with self.assertRaises(ValueError):
            codex.trace([{'type': 'turn.failed'}])

    def test_anonymous_wait_cannot_prove_delegation(self):
        project, _ = codex.prepare('research', self.root)
        seed = codex.git(project, 'rev-parse', 'HEAD')
        (self.root / 'answer.md').write_text(
            'Reuse overdue (loans.py:1-2). It checks due < today. '
            'The caller is status in report.py#L4-L5. Delivery channel unknown.')
        items = [
            {'type': 'command_execution', 'exit_code': 0,
             'aggregated_output': '# Delivery workflow\n# Primary engineer'},
            {'type': 'collab_tool_call', 'tool': 'wait', 'receiver_thread_ids': []},
        ]
        events = [{'type': 'item.completed', 'item': i} for i in items] + [
            {'type': 'turn.completed', 'usage': {'output_tokens': 123}}]
        (self.root / 'events.jsonl').write_text('\n'.join(map(json.dumps, events)))
        report = codex.grade('research', project, seed, self.root)
        self.assertEqual(report['verdict'], 'unverified')
        self.assertEqual(report['metrics']['observed_child_ids'], 0)
        self.assertEqual(report['metrics']['output_tokens'], 123)
        (project / '.coding-agent').mkdir()
        self.assertEqual(codex.grade('research', project, seed, self.root)['verdict'], 'fail')

    def test_wrong_boundary_and_unrelated_citations(self):
        checks = codex.research_checks('Use overdue: due <= today. loans.py:12 report.py:1. Channel unknown.')
        self.assertFalse(checks['strict due date boundary stated'])
        self.assertFalse(checks['late rule cited'])
        self.assertFalse(checks['caller cited'])

    def test_vacuous_regression(self):
        project = self.root / 'project'
        shutil.copytree(codex.LIBRARY / 'reference', project)
        test = project / 'test_loans.py'
        boilerplate = ('import unittest\nfrom loans import overdue\n'
                       'class Case(unittest.TestCase):\n    def test_today(self):\n')
        test.write_text(boilerplate + '        self.assertTrue(True)\n')
        self.assertFalse(codex.test_sensitivity(project, 'fix'))
        test.write_text(boilerplate + '        self.assertFalse(overdue(1, 1))\n')
        self.assertTrue(codex.test_sensitivity(project, 'fix'))

    def test_only_declared_commands_count(self):
        project, _ = codex.prepare('fix', self.root)
        seed = codex.git(project, 'rev-parse', 'HEAD')
        state = project / '.coding-agent'
        (state / 'fix').mkdir(parents=True)
        (state / 'CURRENT').write_text('fix\n')
        ledger = state / 'fix/ledger.md'
        ledger.write_text(f'## intent\nlane: quick\nbase: {seed}\ntiers: unit\n'
                          'test-command-unit: true\ntest-command-extra: python3 -m unittest discover\n')
        self.assertFalse(codex.matches_intent(project, seed, 'quick'))
        ledger.write_text(ledger.read_text().replace('tiers: unit', 'tiers: unit, extra'))
        self.assertTrue(codex.matches_intent(project, seed, 'quick'))

    def test_duplicate_rule(self):
        project = self.root / 'project'
        shutil.copytree(codex.LIBRARY / 'reference', project)
        self.assertTrue(codex.uses_shared_rule(project))
        (project / 'selection.py').write_text(
            'def late_ids(loans, today):\n    return [k for k, due in loans if due < today]\n')
        self.assertFalse(codex.uses_shared_rule(project))

    def test_success_only_suite(self):
        project = self.root / 'project'
        shutil.copytree(codex.LIBRARY / 'reference', project)
        test = project / 'test_delivery.py'
        test.write_text('''import unittest
from reminders import send
class Case(unittest.TestCase):
    def test_ok(self):
        sent = []
        send([('A', 1)], 2, sent.append)
        self.assertEqual(sent, ['Loan A is overdue'])
''')
        self.assertFalse(codex.test_sensitivity(project, 'parallel'))
        with test.open('a') as stream:
            stream.write('''
    def test_error(self):
        with self.assertRaises(ZeroDivisionError):
            send([('A', 1)], 2, lambda message: 1 / 0)
''')
        self.assertTrue(codex.test_sensitivity(project, 'parallel'))


if __name__ == '__main__':
    unittest.main()
