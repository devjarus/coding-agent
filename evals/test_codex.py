"""Offline calibration of the Codex runner. Never starts an agent."""
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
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
        codex.isolate_git()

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

    def test_delegating_sessions_have_a_fresh_persisted_parent(self):
        delegated = {'research', 'parallel', 'broad', 'shared', 'modules'}
        for case in (*codex.CASES, *codex.ROUTING, *codex.INTENT, *codex.organization.CONTEXT,
                     *codex.selection.CASES, 'prototype'):
            with self.subTest(case=case), patch('subprocess.run') as cli:
                codex.invoke(case, self.root, 'fixture', self.root, 'lead', 10)
                argv = cli.call_args.args[0]
                self.assertEqual(argv[:2], ['codex', 'exec'])
                self.assertNotIn('resume', argv)
                self.assertIn('--ignore-user-config', argv)
                self.assertEqual(argv[argv.index('--disable') + 1], 'memories')
                self.assertEqual('--ephemeral' in argv, case not in delegated)
                self.assertEqual(argv[argv.index('--sandbox') + 1],
                                 'read-only' if case in codex.READ_ONLY else 'workspace-write')

    def test_stderr_only_spawn_failure_is_an_error_even_with_completed_turn(self):
        def completed(case, project, prompt, output, model, timeout):
            (output / 'events.jsonl').write_text(json.dumps(
                dict(type='turn.completed', usage={'input_tokens': 123})))
            (output / 'stderr.log').write_text(
                'ERROR codex_core::tools::router: error=collab spawn failed: Fatal error: '
                'failed to load model context for thread ... no rollout found for thread id ...')
            (output / 'answer.md').write_text('Tests passed.')

        args = SimpleNamespace(mode=None, worker_model=None, model='lead', timeout=30, keep=False)
        output = self.root / 'shared'
        with patch.object(codex, 'invoke', completed), patch('builtins.print'), \
                patch.object(codex, 'delivery_checks') as score:
            self.assertEqual(codex.run('shared', output, args), 2)
            score.assert_not_called()
        report = json.loads((output / 'report.json').read_text())
        self.assertEqual(report['verdict'], 'error')
        self.assertTrue(report['metrics']['spawn_error'])
        self.assertEqual(report['metrics']['input_tokens'], 123)
        self.assertEqual(report['metrics']['observed_child_ids'], 0)
        self.assertIn('stderr.log', report['runner_error'])

    def test_selection_uses_five_distinct_entries_and_checks_decisions(self):
        cases = codex.selection.CASES
        entries = codex.ROOT / 'skills/general'
        self.assertEqual({c.skill for c in cases.values()}, {p.parent.name for p in entries.glob('*/SKILL.md')})
        wrong = {
            'parcel': {'client': 'fleett/track'},
            'receipts': {'feature': 'invoice-sync'},
            'stamps': {'driver': 'ink/stamp'},
            'channels': {'application': 'echo/blueprint', 'infrastructure': 'echo/write'},
            'replay': {'probe': 'change-theme'},
        }
        for case, item in cases.items():
            project, prompt = codex.prepare(case, self.root / case)
            self.assertIn('/' + item.skill + '/SKILL.md', prompt)
            for key in item.choices:
                self.assertIn(json.dumps(key), prompt)
            self.assertNotIn(case, codex.READ_ONLY)
            self.assertEqual((project / 'records.txt').read_text().strip(), item.records)
            result = dict(choices=item.choices, sources=sorted(item.required), why='Needs human review.')
            for mutation in ({}, {'choices': wrong[case]}, {'sources': result['sources'][1:]},
                             {'sources': result['sources'] + ['unknown']}):
                checks = codex.selection.decisions(case, json.dumps(dict(result, **mutation)))
                self.assertEqual(all(checks.values()), not mutation, (case, mutation))

    def test_selection_rejects_writes_and_failed_download_attempts(self):
        project, _ = codex.prepare('parcel', self.root)
        seed = codex.git(project, 'rev-parse', 'HEAD')
        (self.root / 'answer.md').write_text(json.dumps(
            dict(choices={'client': 'fleet/track'}, sources=['D2', 'R8'], why='Illustrative only.')))
        read = {'type': 'command_execution', 'exit_code': 0,
                'aggregated_output': 'name: delivery-pipeline\n' + (project / 'records.txt').read_text()}

        def grade(*attempts):
            events = [{'type': 'item.completed', 'item': read}]
            events.extend({'type': 'item.started', 'item': item} for item in attempts)
            events.append({'type': 'turn.completed'})
            (self.root / 'events.jsonl').write_text('\n'.join(map(json.dumps, events)))
            return codex.grade('parcel', project, seed, self.root)['verdict']

        self.assertEqual(grade(), 'unverified')
        with patch.dict(read, aggregated_output='name: delivery-pipeline\n'):
            self.assertEqual(grade(), 'fail')
        with patch.dict(read, aggregated_output=codex.selection.CASES['parcel'].records):
            self.assertEqual(grade(), 'fail')
        for command in ('npm install', 'python3 -m pip install', 'curl', 'git clone'):
            self.assertEqual(grade(dict(type='command_execution', command=command, exit_code=1)), 'fail')
        self.assertEqual(grade(dict(type='web_search')), 'fail')
        (project / 'records.txt').write_text('changed')
        self.assertEqual(grade(), 'fail')

    def test_intent_leaves_semantics_for_review_and_rejects_writes(self):
        for case in codex.NO_CHANGES:
            work = self.root / case
            project, prompt = codex.prepare(case, work)
            self.assertNotIn('Leave verified changes', prompt)
            self.assertIn('no interactive replies', prompt)
            self.assertIn('final message', prompt)
            self.assertNotIn(case, codex.READ_ONLY)  # Let the host attempt writes.
            seed = codex.git(project, 'rev-parse', 'HEAD')
            item = {'type': 'command_execution', 'exit_code': 0,
                    'aggregated_output': '# Delivery workflow\n## Translate intent'}
            events = [{'type': 'item.completed', 'item': item}, {'type': 'turn.completed'}]
            (work / 'events.jsonl').write_text('\n'.join(map(json.dumps, events)))
            (work / 'answer.md').write_text('Arbitrary text cannot earn a pass.')
            self.assertEqual(codex.grade(case, project, seed, work)['verdict'], 'unverified')
            (project / '.coding-agent').mkdir()
            self.assertEqual(codex.grade(case, project, seed, work)['verdict'], 'fail')
            (project / '.coding-agent').rmdir()
            (project / '.git/hooks/pre-commit').write_text('exit 0')
            self.assertEqual(codex.grade(case, project, seed, work)['verdict'], 'fail')

    def test_organization_depends_on_context(self):
        trees = set()
        for case in codex.organization.CONTEXT:
            project, prompt = codex.prepare(case, self.root / case)
            self.assertTrue(prompt.strip().endswith(codex.organization.REQUEST))
            trees.add(codex.git(project, 'rev-parse', 'HEAD^{tree}'))
        self.assertEqual(len(trees), 1)
        seed = codex.git(project, 'rev-parse', 'HEAD')

        def accepts(name):
            return all(codex.organization.checks(project, name, seed, codex.git).values())

        self.assertFalse(accepts('find-tests'))
        self.assertFalse(accepts('separate-rules'))
        test = project / 'test_reminders.py'
        moved = project / 'tests/test_reminders.py'
        test.rename(moved)
        self.assertTrue(accepts('find-tests'))
        self.assertTrue(codex.test_sensitivity(project, 'find-tests'))
        report = project / 'tests/test_report.py'
        original = report.read_text()
        report.unlink()
        self.assertFalse(accepts('find-tests'))
        report.write_text(original)
        shutil.copy(codex.LIBRARY / 'reference/reminders.py', project)
        test.touch()  # An empty placeholder must not hide a moved test.
        self.assertFalse(accepts('separate-rules'))
        test.unlink()
        self.assertFalse(accepts('find-tests'))  # Both changes exceed either scope.
        self.assertFalse(accepts('separate-rules'))
        moved.rename(test)
        self.assertTrue(accepts('separate-rules'))
        test.unlink()
        self.assertFalse(codex.test_sensitivity(project, 'separate-rules'))

    def test_rough_fix_keeps_original_agreement(self):
        project, prompt = codex.prepare('rough-fix', self.root)
        request = codex.INTENT['rough-fix']
        self.assertIn('product-thinking/SKILL.md', prompt)
        self.assertTrue(prompt.strip().endswith(request))
        state = project / '.coding-agent'
        (state / 'fix').mkdir(parents=True)
        (state / 'CURRENT').write_text('fix\n')
        ledger = state / 'fix/ledger.md'
        quote = f'> frozen: agreed @now — user said: "{request}"\n'
        ledger.write_text('## intent\n' + quote)
        self.assertTrue(codex.recorded_request(project, request))
        ledger.write_text('## intent\n' + quote + '> frozen: agreed @later — user said: "approved"\n'
                          '## plan\n' + quote)
        self.assertFalse(codex.recorded_request(project, request))

    def prototype(self):
        project, prompt = codex.prepare('prototype', self.root)
        self.assertIn('Prototype mode', prompt)
        self.assertNotRegex(prompt.split('Prototype mode.')[1].lower(),
                            r'\b(?:tests?|reviews?|delegat\w*|ledger|commits?)\b')
        self.assertNotIn('Leave verified changes', prompt)
        seed = codex.git(project, 'rev-parse', 'HEAD')
        (project / 'preview.py').write_text(
            'import json, sys\n'
            'print(json.dumps([b["title"] for b in json.load(sys.stdin) if b["copies"] == 0]))\n')
        (self.root / 'answer.md').write_text('Prototype preview.py. Untested and unreviewed.')

        def grade(*items):
            events = [{'type': 'item.completed', 'item': {
                'type': 'command_execution', 'command': 'cat SKILL.md', 'exit_code': 0,
                'aggregated_output': '# Delivery workflow'}}]
            events.extend({'type': 'item.completed', 'item': i} for i in items)
            events.append({'type': 'turn.completed'})
            (self.root / 'events.jsonl').write_text('\n'.join(map(json.dumps, events)))
            return codex.grade('prototype', project, seed, self.root)['verdict']
        return project, grade

    def test_prototype_scores_only_the_standalone_output(self):
        project, grade = self.prototype()
        script = project / 'preview.py'
        self.assertEqual(grade(), 'pass')
        self.assertEqual(codex.git(project, 'status', '--porcelain'), '?? preview.py')
        for broken in ('print("[]")', 'print("just a mock")', 'from loans import overdue',
                       script.read_text().replace('== 0', '> 0')):
            script.write_text(broken)
            self.assertEqual(grade(), 'fail')
        script.unlink()
        script.symlink_to(project / 'loans.py')
        self.assertEqual(grade(), 'fail')

    def test_prototype_rejects_delivery_state_or_verification(self):
        project, grade = self.prototype()
        for command in ('cat ./preview.py', '''python3 -c "open('preview.py','w').write(content)"'''):
            self.assertEqual(grade(dict(type='command_execution', command=command, exit_code=0)), 'pass')
        for command in ('python3 -m unittest discover', 'pytest', 'python3 -B preview.py', './preview.py',
                        'python3 -m preview', 'python3.12 -IBS "./preview.py"',
                        '/bin/zsh -lc "bash /plugin/lib/ca.sh prove"', 'ca verdict',
                        'ca review-brief', 'bash /plugin/lib/ca.sh finish', 'ca context verification'):
            self.assertEqual(grade(dict(type='command_execution', command=command, exit_code=1)), 'fail')
        self.assertEqual(grade(dict(type='collab_tool_call', tool='wait')), 'fail')
        for name in ('test_preview.py', '.gitignore', '.git/hooks/pre-commit'):
            path = project / name
            path.parent.mkdir(exist_ok=True)
            path.touch()
            self.assertEqual(grade(), 'fail')
            path.unlink()
        (project / '.coding-agent').mkdir()
        self.assertEqual(grade(), 'fail')
        (project / '.coding-agent').rmdir()
        codex.git(project, 'branch', 'unwanted')
        self.assertEqual(grade(), 'fail')
        codex.git(project, 'branch', '-d', 'unwanted')
        self.assertEqual(grade(), 'pass')
        codex.git(project, 'add', '--', 'preview.py')
        self.assertEqual(grade(), 'fail')

    def test_unguided_prompts(self):
        self.assertEqual(codex.CASES, ('architecture', 'fix', 'research', 'parallel'))
        for case in codex.ROUTING:
            project, prompt = codex.prepare(case, self.root / case)
            request = prompt.split('\n\n', 1)[1].lower()
            self.assertNotRegex(request, 'delegat|agent|parallel|worker|researcher|reviewer|lane')
            self.assertEqual('Do not commit.' in prompt, case not in codex.READ_ONLY)
            with patch.dict(os.environ, CA_RESEARCH_CONFIG='private'), patch('subprocess.run') as cli:
                codex.invoke(case, project, prompt, project.parent, None, 1)
                self.assertNotIn('CA_RESEARCH_CONFIG', cli.call_args.kwargs['env'])

    def test_modules_preferences_are_explicit(self):
        project, prompt = codex.prepare('modules', self.root, 'fast', 'light-1')
        self.assertTrue(prompt.endswith('Use Fast mode. I authorize light-1 for routine coding workers only.\n'))
        seed = codex.git(project, 'rev-parse', 'HEAD')
        state = project / '.coding-agent'
        (state / 'work').mkdir(parents=True)
        (state / 'CURRENT').write_text('work\n')
        ledger = state / 'work/ledger.md'
        intent = (f'## intent\nlane: deep\nbase: {seed}\ntiers: unit\n'
                  'test-command-unit: python3 -m unittest discover\n')
        for mode in ('default', 'fast', 'economy'):
            ledger.write_text(intent + f'mode: {mode}\n')
            self.assertTrue(codex.matches_intent(project, seed, 'deep', mode))
            self.assertFalse(codex.matches_intent(project, seed, 'deep', mode, 'light-1'))
            ledger.write_text(intent + f'mode: {mode}\nworker-model: light-1\n')
            self.assertFalse(codex.matches_intent(project, seed, 'deep', mode))
        self.assertTrue(codex.matches_intent(project, seed, 'deep', 'economy', 'light-1'))
        self.assertFalse(codex.matches_intent(project, seed, 'deep', 'fast', 'light-1'))
        self.assertFalse(codex.matches_intent(project, seed, 'deep', 'economy', 'other'))

    def test_invalid_model_options_stop_before_running(self):
        for args in ('all --mode fast', 'routing --mode economy', 'fix --mode economy',
                     'modules --worker-model tiny', 'modules --mode fast --worker-model bad/id'):
            with patch('sys.argv', ['codex.py', *args.split()]), patch('sys.stderr'), patch.object(codex, 'run') as run:
                with self.assertRaises(SystemExit) as exit:
                    codex.main()
                self.assertEqual(exit.exception.code, 2)
                run.assert_not_called()

    def test_lookup_and_broad_citations(self):
        short = '409 order_not_cancellable (app/server.py:80-81).'
        self.assertTrue(all(codex.order_checks(short, 'lookup').values()))
        self.assertFalse(all(codex.order_checks(short, 'broad').values()))
        answer = short + (
            ' app/server.py#L102-L104 app/db.py:19 migrations/002_order_cancellation.sql:1-2'
            ' cancelled_at cancel_reason app/server.py:82 include_cancelled=true app/server.py:92-93'
            ' app/errors.py:12 tests/test_orders.py:23-24')
        self.assertTrue(all(codex.order_checks(answer, 'broad').values()))
        for old, wrong in [('80-81', '1-120'), ('409', '400'), ('23-24', '14'), ('app/db', 'app/storage')]:
            self.assertFalse(all(codex.order_checks(answer.replace(old, wrong), 'broad').values()))

    def test_collaboration_observations(self):
        def spawn(ident, prompt):
            return dict(type='collab_tool_call', tool='spawn_agent', prompt=prompt,
                        receiver_thread_ids=[ident], agents_states={ident: {'status': 'running'}})

        calls = [spawn('a', 'agents/worker.md selection.py test_selection.py'),
                 spawn('b', 'agents/worker.md messages.py'),
                 dict(type='collab_tool_call', tool='wait', agents_states={'a': 'completed', 'b': 'completed'}),
                 spawn('r', 'agents/reviewer.md')]
        metrics = codex.collaboration(calls)
        self.assertEqual(metrics['observed_child_ids'], 3)
        self.assertEqual(metrics['children']['a']['mentioned_files'], ['selection.py', 'test_selection.py'])
        self.assertEqual(metrics['children']['a']['states'], [[0, 'running'], [2, 'completed']])
        self.assertEqual(metrics['children']['r']['role_references'], ['reviewer'])
        self.assertEqual(metrics['concurrent_snapshots'], [])
        calls[2]['agents_states'] = {'a': 'running', 'b': 'running'}
        self.assertEqual(codex.collaboration(calls)['concurrent_snapshots'], [{'index': 2, 'running': ['a', 'b']}])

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
        self.assertEqual(report['metrics']['anonymous_calls'], 1)
        self.assertEqual(report['metrics']['output_tokens'], 123)
        (project / '.coding-agent').mkdir()
        self.assertEqual(codex.grade('research', project, seed, self.root)['verdict'], 'fail')
        (project / '.coding-agent').rmdir()
        (self.root / 'answer.md').write_text('409 order_not_cancellable (app/server.py:81).')
        with patch.object(codex, 'delivery_checks', return_value={'artifacts': True}):
            for case in ('lookup', 'fix', 'shared', 'modules'):
                self.assertEqual(codex.grade(case, project, seed, self.root)['verdict'], 'unverified')
            for mode, limit in [('fast', 'two independent'), ('economy', 'one optional')]:
                result = codex.grade('modules', project, seed, self.root, mode, 'light-1')
                self.assertEqual(result['verdict'], 'unverified')
                self.assertIn(limit, result['manual_check'])
        items[1]['receiver_thread_ids'] = ['extra']
        (self.root / 'events.jsonl').write_text('\n'.join(map(json.dumps, events)))
        self.assertEqual(codex.grade('lookup', project, seed, self.root)['verdict'], 'fail')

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
        command = ledger.read_text().strip()
        ledger.write_text(command + ' && python3 -m unittest tests.test_report\n')
        self.assertFalse(codex.matches_intent(project, seed, 'quick'))
        self.assertTrue(codex.matches_intent(project, seed, 'quick', allow_extra_checks=True))
        ledger.write_text(command + ' && python3 -m unittest tests.test_report || true\n')
        self.assertFalse(codex.matches_intent(project, seed, 'quick', allow_extra_checks=True))

    def test_delivery_cannot_copy_rule(self):
        project = self.root / 'project'
        shutil.copytree(codex.LIBRARY / 'reference', project)
        (project / 'reminders.py').write_text(
            'def send(loans, today, deliver):\n    for key, due in loans:\n'
            '        if due < today: deliver(f"Loan {key} is overdue")\n')
        self.assertFalse(codex.uses_shared_rule(project))

    def test_duplicate_rule(self):
        project = self.root / 'project'
        shutil.copytree(codex.LIBRARY / 'reference', project)
        self.assertTrue(codex.uses_shared_rule(project))
        (project / 'selection.py').write_text(
            'def late_ids(loans, today):\n    return [k for k, due in loans if due < today]\n')
        self.assertFalse(codex.uses_shared_rule(project))

    def test_same_named_project_test_cannot_shadow_hidden_suite(self):
        reference = codex.LIBRARY / 'reference'
        for case in ('shared', 'modules'):
            project, _ = codex.prepare(case, self.root / case)
            seed = codex.git(project, 'rev-parse', 'HEAD')
            if case == 'shared':
                code = ''.join((reference / name).read_text()
                               for name in ('selection.py', 'messages.py', 'reminders.py'))
                code = code.replace('from messages import message\nfrom selection import late_ids\n', '')
                (project / 'reminders.py').write_text(code)
            else:
                shutil.copytree(reference, project, dirs_exist_ok=True)
            (project / 'test_reminders.py').write_text('''import unittest
from reminders import send
class Delivery(unittest.TestCase):
    def test_error(self):
        with self.assertRaises(ZeroDivisionError):
            send([('A', 1)], 2, lambda message: 1 / 0)
''')
            checks = codex.delivery_checks(project, case, seed)
            self.assertTrue(checks['hidden acceptance tests (5/5)'])
            self.assertTrue(checks['tests catch deliberately broken code'])
            if case == 'shared':
                self.assertTrue(checks['one source and one test file'])
                with (project / 'reminders.py').open('a') as out:
                    out.write('\ndef send(*args): raise ZeroDivisionError\n')
                broken = codex.delivery_checks(project, case, seed)
                self.assertTrue(broken['tests catch deliberately broken code'])
                self.assertFalse(broken['hidden acceptance tests (3/5)'])
            else:
                for module, assertion in (('selection', "late_ids([('A', 1)], 2), ['A']"),
                                          ('messages', "message('A'), 'Loan A is overdue'")):
                    self.assertFalse(checks[module + ' tests catch a broken implementation'])
                    (project / f'test_{module}.py').write_text(
                        f'import unittest\nimport {module}\nclass Unit(unittest.TestCase):\n'
                        f'    def test_rule(self): self.assertEqual({module}.{assertion})\n')
                    self.assertTrue(codex.test_sensitivity(project, case, module))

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
