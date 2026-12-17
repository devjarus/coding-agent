"""Exercise the booking benchmark's assignment boundaries and saved reports offline."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import worker_eval as runner
import worker_report as reports


class BookingRunner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_booking_brief_selects_roles_and_phase(self):
        for arm in runner.FIXED_TEAMS:
            for phase in runner.PHASES:
                with self.subTest(arm=arm, phase=phase):
                    brief = runner.prompt(arm, ('booking',), phase, self.root, 'lead-model',
                                          'worker-model-id', task=runner.BOOKING)
                    self.assertIn((runner.BOOKING / phase).read_text().strip(), brief)
                    self.assertIn('reviewer', brief)
                    self.assertEqual('worker-model-id' in brief, arm == 'mixed')
                    for name in ('lifecycle', 'policy'):
                        self.assertEqual(name in brief, arm != 'solo')
                    self.assertNotIn('csv_xml', brief)
                    self.assertNotIn('Assigned formats', brief)

    def test_package_and_tests_round_trip_without_runtime_state(self):
        package = self.root / 'booking'
        package.mkdir()
        (self.root / '.coding-agent').mkdir()
        (self.root / '.coding-agent/ledger.md').write_text('private state')
        (self.root / '.gitignore').write_text('.coding-agent/\n')
        before = runner.snapshot(self.root, pipeline=True, task=runner.BOOKING)
        self.assertEqual(set(before), {'.gitignore'})
        edits = {'booking/__init__.py': b'# API', 'booking/__main__.py': b'# CLI',
                 'booking/store.py': b'# DB', 'test_store.py': b'# tests'}
        for name, data in edits.items():
            (self.root / name).write_bytes(data)
        after = runner.snapshot(self.root, pipeline=True, task=runner.BOOKING)
        self.assertEqual(runner.collect(before, after, ('booking',), task=runner.BOOKING), edits)
        with self.assertRaises(ValueError):
            runner.collect(before, {**after, '.gitignore': b'booking/'}, ('booking',), task=runner.BOOKING)
        (package / 'alias.py').symlink_to('store.py')
        with self.assertRaises(ValueError):
            runner.snapshot(self.root, pipeline=True, task=runner.BOOKING)

    def test_two_phase_trial_preserves_prior_package_for_rollback(self):
        args = SimpleNamespace(host='codex', model='fixture', timeout=30, task='booking')
        module = 'booking/__init__.py'

        def host(*args, cwd, stdin, stdout, **kwargs):
            phase = Path(stdin.name).parents[1].name
            if phase == 'phase2':
                self.assertEqual((cwd / module).read_text(), '# phase1')
            (cwd / 'booking').mkdir(exist_ok=True)
            (cwd / module).write_text('# ' + phase)
            (cwd / 'test_booking.py').write_text('# test ' + phase)
            print('{"type":"item.completed","item":{"type":"agent_message","id":"done"}}', file=stdout)
            print('{"type":"turn.completed","usage":{"input_tokens":7}}', file=stdout)
            return SimpleNamespace(returncode=0)

        def grade(files, phase, previous):
            self.assertEqual(files[module], b'# ' + Path(phase).stem.encode())
            self.assertEqual(previous.get(module), None if phase == 'phase1.md' else b'# phase1')
            return dict(passed=1, total=1, unit_green=True, detected_regressions=['booking'])

        env = dict(PATH=os.environ['PATH'], HOME=str(self.root), GIT_CONFIG_NOSYSTEM='1',
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CEILING_DIRECTORIES=str(self.root))
        folder = self.root / 'native-1'
        with patch.dict(os.environ, env, clear=True), patch.object(runner, 'bounded', host), \
                patch.object(runner, 'grade_booking', grade), redirect_stdout(io.StringIO()):
            result = runner.trial(args, 'native', 1, folder, None)
        self.assertTrue(runner.successful(result))
        self.assertEqual((folder / 'phase1/snapshot' / module).read_text(), '# phase1')
        self.assertEqual((folder / 'phase2/snapshot' / module).read_text(), '# phase2')

    def test_saved_scores_and_reverified_staffing_match_booking(self):
        plan = dict(task='booking', arms=['mixed'], reps=1, host='codex', model='lead', worker_model='light')
        runner.save(self.root / 'plan.json', plan)
        folder = self.root / 'mixed-1'
        folder.mkdir()
        phases = [dict(phase=p, score=dict(passed=7, total=7, unit_green=True,
                                          detected_regressions=['booking'])) for p in runner.PHASES]
        result = dict(arm='mixed', repetition=1, phases=phases, status='pass')

        def row(verify=False):
            runner.save(folder / 'report.json', result)
            header, data = reports.report(self.root, verify).splitlines()[-2:]
            return dict(zip(header.split('\t'), data.split('\t')))

        self.assertEqual(row()['status'], 'pass')
        teams = [dict(thread_id=p, verified=True, credits=1.25, requests=14,
                      roles=[dict(name='lead', credits=0.75, requests=8)]) for p in runner.PHASES]
        with patch.object(reports, 'inspect_phase', side_effect=teams) as inspect:
            data = row(verify=True)
        self.assertEqual(inspect.call_args_list, [
            call(folder / Path(p).stem / '0/events.jsonl', 'mixed', 'lead', 'light',
                 builders=('lifecycle', 'policy')) for p in runner.PHASES])
        self.assertEqual(data['staffing'], 'verified')
        self.assertEqual(data['team_est_credits'], '2.500')
        self.assertEqual(data['lead_est_credits'], '1.500')
        self.assertEqual(data['team_requests'], '28')
        self.assertEqual(data['lead_requests'], '16')
        self.assertEqual(data[runner.PHASES[0]], '7/7 ok 1/1')
        phases[1]['score']['detected_regressions'] = []
        self.assertEqual(row()['status'], 'invalid')
        result['status'] = 'fail'
        self.assertEqual(row()[runner.PHASES[1]], '7/7 ok 0/1')
        phases[1]['score']['detected_regressions'] = ['csv']
        self.assertEqual(row()['status'], 'incomplete')
        runner.save(self.root / 'plan.json', dict(plan, task='unknown'))
        with self.assertRaisesRegex(ValueError, 'unknown task'):
            reports.report(self.root)


if __name__ == '__main__':
    unittest.main()
