"""Exercise integration and trace accounting with fake hosts and trusted fixtures."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import worker_eval as runner
import worker_grade as grader


class WorkerEval(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.temp = Path(tmp.name).resolve()
        env = dict(PATH=os.environ['PATH'], HOME=str(self.temp), GIT_CONFIG_NOSYSTEM='1',
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CEILING_DIRECTORIES=str(self.temp))
        clean = patch.dict(os.environ, env, clear=True)
        clean.start()
        self.addCleanup(clean.stop)
        forbid_host = patch.object(runner, 'bounded', side_effect=AssertionError('unexpected live host'))
        forbid_host.start()
        self.addCleanup(forbid_host.stop)
        self.args = SimpleNamespace(host='codex', model='fixture', worker_model='light', timeout=30)

    def test_plan_only_and_host_flags(self):
        with self.assertRaisesRegex(AssertionError, 'unexpected live host'):
            runner.launch('codex', 'fixture', 'native', None, self.temp, self.temp, 'fixture', 1)
        with patch.object(sys, 'argv', ['worker_eval.py', '--model', 'fixture',
                                        '--arms', 'worker1', 'worker2', 'worker4']), \
                patch.object(runner, 'isolated') as probe, patch.object(runner, 'trial') as run, \
                redirect_stdout(io.StringIO()) as output:
            self.assertEqual(runner.main(), 0)
            self.assertIn('14 host sessions', output.getvalue())
            probe.assert_not_called()
            run.assert_not_called()
        args = self.temp, self.temp / 'scratch'
        codex = runner.command('codex', 'fixture', 'worker4', *args)
        self.assertEqual(codex[codex.index('--add-dir') + 1], str(args[1]))
        self.assertIn('shell_environment_policy.set.TMPPREFIX=' + json.dumps(str(args[1] / 'zsh')), codex)
        self.assertEqual(codex[codex.index('--sandbox') + 1], 'workspace-write')
        self.assertEqual(codex[codex.index('multi_agent') - 1], '--disable')
        self.assertIn('--ephemeral', codex)
        for arm in runner.FLOW:
            cmd = runner.command('codex', 'fixture', arm, *args)
            self.assertNotIn('multi_agent', cmd)
            self.assertNotIn('--ephemeral', cmd)
            self.assertNotIn('resume', cmd)
            self.assertIn('memories', cmd)
            self.assertIn('workspace-write', cmd)
        claude = runner.command('claude', 'fixture', 'native', *args)
        self.assertNotIn('--plugin-dir', claude)
        self.assertNotIn('bypassPermissions', claude)
        pipeline = runner.command('claude', 'fixture', 'pipeline', *args)
        self.assertIn('--plugin-dir', pipeline)
        for verb in ('enter', 'context', 'review-brief', 'finish'):
            permission = f'Bash(bash {self.temp}/lib/ca.sh {verb}:*)'
            self.assertIn(permission, pipeline)
            self.assertNotIn(permission, claude)

    def test_mixed_model_authority_is_scoped_to_workers(self):
        for arm in runner.FIXED_TEAMS:
            request = runner.prompt(arm, runner.FORMATS, runner.PHASES[0], self.temp, 'lead', 'light')
            self.assertEqual('light' in request, arm == 'mixed')
            self.assertIn('reviewer', request)
            self.assertEqual('csv_xml' in request, arm != 'solo')
            self.assertNotIn(arm, runner.DEFAULT_ARMS)
        for extra in (['--arms', 'mixed'], ['--arms', 'team', '--worker-model', 'light'],
                      ['--arms', 'mixed', '--worker-model', 'lead'],
                      ['--arms', 'mixed', '--worker-model', 'light', '--host', 'claude']):
            with patch.object(sys, 'argv', ['bench', '--model', 'lead', *extra]), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    runner.main()
                self.assertEqual(error.exception.code, 2)

    def test_correct_artifacts_require_verified_roles_in_both_phases(self):
        for verified in (False, True):
            with patch.object(runner, 'pipeline_receipts', side_effect=[('a', 'pass'), ('b', 'pass')]), \
                    patch.object(runner, 'inspect_phase', side_effect=[
                        dict(thread_id=name, verified=verified, roles=[], credits=None, issues=[])
                        for name in runner.PHASES]) as audit:
                result = self.trial('mixed', 'roles-' + str(verified))
                self.assertEqual(result['status'], 'pass')
                self.assertEqual(audit.call_count, 2)
                self.assertEqual(runner.successful(result), verified)

    def trial(self, arm, name, *, mutate=None, caught=runner.FORMATS, diagnostics=''):
        width = runner.WIDTH[arm]
        rendezvous = threading.Barrier(width, timeout=10)
        all_files = runner.owned(runner.FORMATS)

        def host(argv, timeout, *, cwd, stdin, stdout, stderr, env):
            scratch = Path(env['TMPDIR'])
            self.assertTrue(scratch.is_dir())
            self.assertEqual(scratch.parent, Path(stdin.name).parent)
            self.assertEqual(argv[argv.index('--add-dir') + 1], str(scratch))
            request = stdin.read()
            assignment = re.search(r'Assigned formats: ([^.]+)', request)[1].split(', ')
            phase = Path(stdin.name).parents[1].name
            rendezvous.wait()
            if phase == 'phase2':
                for file in all_files:
                    self.assertEqual((cwd / file).read_bytes(), b'# phase1')
            for file in runner.owned(assignment):
                (cwd / file).write_text('# ' + phase)
            if mutate:
                mutate(cwd, stdout)
            stderr.write(diagnostics)
            print(json.dumps(dict(type='item.completed', item=dict(type='agent_message', id='a'))),
                  file=stdout)
            print(json.dumps(dict(type='turn.completed', usage=dict(input_tokens=7))), file=stdout)
            return SimpleNamespace(returncode=0)

        def score(files, phase, previous):
            if caught is None:
                raise RuntimeError('unavailable')
            for file in all_files:
                self.assertEqual(files[file], b'# ' + Path(phase).stem.encode())
                if phase == 'phase2.md':
                    self.assertEqual(previous[file], b'# phase1')
            return dict(total=1, passed=1, unit_green=True, detected_regressions=list(caught))

        with patch.object(runner, 'bounded', host), patch.object(runner, 'grade', score), \
                redirect_stdout(io.StringIO()):
            return runner.trial(self.args, arm, 1, self.temp / name, self.temp / 'plugin')

    def test_concurrent_disjoint_outputs_feed_the_next_phase(self):
        for width in (1, 2, 4):
            report = self.trial(f'worker{width}', str(width))
            self.assertEqual(report['status'], 'pass')
            self.assertEqual(report['usage']['input_tokens'], 14 * width)
            self.assertIsNone(report['usage']['cost_usd'])
            self.assertEqual(len(report['phases']), 2)
            for phase in report['phases']:
                self.assertEqual(phase['peak_processes'], width)
                formats = [fmt for row in phase['sessions'] for fmt in row['assigned']]
                self.assertCountEqual(formats, runner.FORMATS)

    def test_hidden_pass_alone_cannot_cover_weak_tests(self):
        report = self.trial('native', 'weak', caught=runner.FORMATS[:-1])
        self.assertEqual(report['status'], 'fail')

    def test_failed_reviewer_can_be_invisible_in_the_event_stream(self):
        with patch.object(runner, 'pipeline_receipts', side_effect=[('a', 'block'), ('b', 'block')]):
            report = self.trial('pipeline', 'blocked', diagnostics='error=collab spawn failed: no context')
        self.assertEqual(report['status'], 'pass')
        self.assertTrue(report['fresh_unit_proof'])
        self.assertFalse(report['review_pass'])
        self.assertTrue(report['spawn_error'])
        self.assertFalse(runner.successful(report))
        with patch.object(runner, 'pipeline_receipts', side_effect=[('a', 'pass'), ('b', 'pass')]):
            self.assertTrue(runner.successful(self.trial('pipeline', 'ok')))

    def test_grade_error_preserves_completed_usage(self):
        with self.assertRaisesRegex(RuntimeError, 'unavailable'):
            self.trial('native', 'error', caught=None)
        report = json.loads((self.temp / 'error/report.json').read_text())
        self.assertEqual(report['status'], 'incomplete')
        self.assertEqual(report['phases'][0]['grading_error'], 'unavailable')
        self.assertEqual(report['phases'][0]['usage']['input_tokens'], 7)

    def test_pipeline_requires_current_command_scope_and_source(self):
        runner.git(self.temp, 'init', '-q', '--template=')
        seed = self.temp / '.git'
        state = self.temp / '.coding-agent'
        feature = state / 'sample'
        feature.mkdir(parents=True)
        (state / 'CURRENT').write_text('sample\n')
        text = 'tiers: unit\ntest-command-unit: ' + grader.UNIT_COMMAND + '\n'
        (feature / 'ledger.md').write_text('## intent\n' + text)
        files = {'exports.py': b'# fixture'}
        sha = lambda b: hashlib.sha256(b).hexdigest()
        entry = dict(id=1, kind='test', tier='unit', cmd=grader.UNIT_COMMAND, exit=0,
                     tree_sha=sha(('000 ' + sha(files['exports.py']) + '  exports.py\n').encode()),
                     intent_sha=sha(text.encode()))
        record = feature / 'evidence.jsonl'
        line = lambda **kw: json.dumps(dict(entry, **kw), separators=(',', ':')) + '\n'
        record.write_text(line())
        self.assertEqual(grader.pipeline_receipts(self.temp, files, seed), (entry['intent_sha'], 'block'))
        (feature / 'review.md').write_text('## findings\n')
        record.write_text(line(kind='review') + line(id=2))
        self.assertEqual(grader.pipeline_receipts(self.temp, files, seed), (entry['intent_sha'], 'block'))
        record.write_text(line() + line(id=2, kind='review'))
        self.assertEqual(grader.pipeline_receipts(self.temp, files, seed), (entry['intent_sha'], 'pass'))
        record.write_text(line(at='2026-12-17T00:00:10Z') + line(id=2, kind='review', at='2026-12-17T00:00:14Z'))
        for start, end, expected in [(10.9, 14.2, 'pass'), (9, 12, 'block'), (12, 15, 'block')]:
            reviewer = dict(start=1797465600 + start, end=1797465600 + end)
            self.assertEqual(grader.pipeline_receipts(self.temp, files, seed, reviewer)[1], expected)
        self.assertIsNone(grader.pipeline_receipts(self.temp, {'exports.py': b'changed'}, seed)[0])
        for data in (line(cmd='true'), line(intent_sha='stale'), line() + line(id=2, exit=1)):
            record.write_text(data)
            self.assertIsNone(grader.pipeline_receipts(self.temp, files, seed)[0])

    def test_fix_requires_a_new_review_after_new_proof_on_the_same_intent(self):
        def receipt(second, tree, kind='test', **fields):
            row = dict(kind=kind, tier='unit', cmd=grader.UNIT_COMMAND, exit=0, tree_sha=tree,
                       intent_sha='scope', at=f'2026-12-17T00:00:{second:02d}Z')
            return json.dumps(dict(row, **fields))

        first, final, verdict = receipt(10, 'old'), receipt(15, 'new'), receipt(20, 'new', 'review')
        base = 1797465600
        def verified(rows, starts=(11, 16), end=19):
            reviewer = dict(start=base+11, review_starts=[base+s for s in starts], end=base+end)
            return grader.review_after_proof(rows, 'scope', 'new', reviewer)

        rows = [first, final, verdict]
        self.assertTrue(verified(rows))
        for starts in ([], [11], [10, 16], [11, 14], [11, 19, 16]):
            self.assertFalse(verified(rows, starts))
        self.assertFalse(verified(rows, end=21))
        self.assertFalse(verified([final, verdict]))
        self.assertFalse(verified([first, final, receipt(16, 'other'), verdict]))
        for bad in (dict(exit=1), dict(cmd='true'), dict(intent_sha='different')):
            self.assertFalse(verified([receipt(10, 'old', **bad), final, verdict]))

    def test_invalid_session_or_scope_never_integrated(self):
        def timeout(root, out):
            raise subprocess.TimeoutExpired('fixture', 1)

        for label, mutate in {
            'timeout': timeout,
            'truncated': lambda root, out: out.write('bad json\n'),
            'nested': lambda root, out: out.write('{"type":"item.completed","item":{"type":"collab_tool_call"}}\n'),
            'shared': lambda root, out: (root / 'exports.py').write_text('changed'),
            'deleted': lambda root, out: (root / 'html_export.py').unlink(),
            'stage': lambda root, out: runner.git(root, 'add', '--', 'csv_export.py'),
            'commit': lambda root, out: runner.git(root, '-c', 'user.name=fixture', '-c',
                                                  'user.email=fixture@local', 'commit', '--allow-empty',
                                                  '-qm', 'unexpected'),
        }.items():
            with self.subTest(label=label):
                with self.assertRaises(RuntimeError):
                    self.trial('worker1', label, mutate=mutate)
                trial = self.temp / label
                self.assertEqual(json.loads((trial / 'report.json').read_text())['status'], 'incomplete')
                self.assertFalse((trial / 'integrated/test_csv_export.py').exists())

    def test_artifact_boundaries(self):
        with self.assertRaises(ValueError):
            runner.collect({}, {'csv_export.py': b'', 'json_export.py': b''}, ['csv'])
        for kind in ('symlink', 'dir', 'executable', 'large', 'hardlink'):
            folder = self.temp / kind
            folder.mkdir()
            target = folder / 'csv_export.py'
            if kind == 'symlink':
                target.symlink_to(self.temp / 'missing')
            elif kind == 'dir':
                target.mkdir()
            elif kind == 'hardlink':
                (self.temp / 'shared').touch()
                os.link(self.temp / 'shared', target)
            else:
                target.write_bytes(b'x' * (1024 * 1024 + 1 if kind == 'large' else 1))
                if kind == 'executable':
                    target.chmod(0o755)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                runner.snapshot(folder)

    def test_trusted_reference_detects_privacy_rollback_and_missing_tests(self):
        # Only checked-in Python fixtures are executed in this offline calibration.
        def trusted(root, mode, *args):
            self.assertEqual((root / 'hidden').exists(), mode == 'hidden')
            if mode == 'hidden':
                self.assertFalse(list((root / 'app').glob('test_*.py')))
            cmd = (['-c', grader.UNIT] if mode == 'unit' else ['score.py', '.', 'app', *args])
            return subprocess.check_output([sys.executable, '-IB', *cmd], cwd=root, text=True)

        files = runner.snapshot(runner.TASK / 'reference')
        old = {k: v.replace(b'row.get("private")', b'False') for k, v in files.items()}
        with patch.object(grader, 'isolated', trusted):
            score = grader.grade(files, 'phase2.md', old)
            self.assertEqual(score['passed'], 16)
            self.assertTrue(score['unit_green'])
            self.assertCountEqual(score['detected_regressions'], runner.FORMATS)
            score = grader.grade(old, 'phase2.md', files)
            self.assertEqual(score['by_tag']['dec'], [0, 4])
            self.assertEqual(score['passed'], 12)
            files.pop('test_html_export.py')
            score = grader.grade(files, 'phase2.md', old)
            self.assertEqual(score['passed'], 16)
            self.assertFalse(score['unit_green'])
            self.assertCountEqual(score['detected_regressions'], ('csv', 'json', 'xml'))


if __name__ == '__main__':
    unittest.main()
