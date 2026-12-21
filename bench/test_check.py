"""Exercise the quick benchmark without model calls."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check


class Benchmark(unittest.TestCase):
    def test_checkout_launcher_plans_on_both_hosts(self):
        cli = [str(HERE.parent / 'test')]
        for host in ('claude', 'codex'):
            for scenario in ('delivery', 'decisions'):
                argv = cli + ['bench', '--host', host, '--model', 'fixture', '--scenario', scenario]
                preview = subprocess.check_output(argv, text=True, cwd=HERE)
                self.assertIn(host + ' fixture', preview)
                self.assertIn('Plan only', preview)
                self.assertIn('2 host sessions' if scenario == 'delivery' else '2 read-only prompts', preview)
        for bad in (['quick', '--live'], ['replay'], ['bench', '--host', 'claude'],
                    ['bench', '--model', 'fixture', '--host', 'claude', '--workers', '4'],
                    ['bench', '--model', 'fixture', '--scenario', 'decisions', '--reps', '3'],
                    ['bench', '--model', 'fixture', '--li']):
            self.assertEqual(subprocess.run(cli + bad, capture_output=True).returncode, 2)

    def test_claude_delivery_uses_plugin_and_requires_a_successful_reviewer_call(self):
        runner = check.runner
        argv = runner.command('claude', 'fixture', 'pipeline', '/plugin', '/tmp/job',
                              check.TASK, '/inputs')
        self.assertIn('Read(//inputs/**)', argv)
        self.assertEqual(argv[argv.index('--plugin-dir') + 1], '/plugin')
        self.assertIn('dontAsk', argv)
        self.assertNotIn('--dangerously-skip-permissions', argv)
        prompt = runner.prompt('pipeline', (), 'phase1.md', '/plugin', task=check.TASK, contracts='/inputs')
        self.assertIn('coding-agent:reviewer', prompt)
        self.assertNotIn('spawn_agent', prompt)
        def dispatch(role):
            tool = dict(type='tool_use', name='Agent', id='r', input=dict(subagent_type=role))
            return dict(type='assistant', message=dict(content=[tool]))
        def returned(key, failed):
            result = dict(type='tool_result', tool_use_id=key, is_error=failed)
            return dict(type='user', message=dict(content=[result]))
        ask = dispatch('coding-agent:reviewer')
        done = returned('r', False)
        end = dict(type='result', subtype='success', is_error=False, total_cost_usd=0.07)
        for trace in ([ask, done], [ask, end], [dispatch('worker'), done, end],
                      [ask, returned('z', False), end], [ask, returned('r', True), end],
                      [dict(ask, parent_tool_use_id='nested'), done, end]):
            self.assertFalse(runner.summarize('claude', trace, require_reviewer=True)['complete'])
        verified = runner.summarize('claude', [ask, done, end], require_reviewer=True)
        self.assertTrue(verified['complete'])
        self.assertEqual(verified['cost_usd'], 0.07)

    def test_old_cli_without_linked_usage_is_caught_before_spending(self):
        with patch.object(check.sys, 'platform', 'linux'), \
                patch.object(check.subprocess, 'check_output', return_value='codex-cli 0.163.0\n'):
            with self.assertRaisesRegex(ValueError, 'token_usage_record'):
                check.preflight()

    def test_model_plan_never_launches_by_default(self):
        cmd = [sys.executable, '-IB', str(HERE / 'check.py')]
        plan = subprocess.check_output(cmd + ['--model', 'fixture', '--worker-model', 'cheap'], text=True)
        self.assertIn("['auto']", plan)
        self.assertIn('up to 6 requested', plan)
        self.assertNotIn('Results:', plan)
        for bad in (['--live'], ['--worker-model', 'cheap'], ['--live', '--replay', '/tmp'],
                    ['--model', 'fixture', '--worker-model', 'fixture']):
            self.assertEqual(subprocess.run(cmd + bad, capture_output=True).returncode, 2)

    def test_bad_saved_runs_fail_before_grading(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for data in [dict(task='booking'), dict(task='fulfillment', arms=['../bad']),
                         dict(task='fulfillment', arms=['auto'], reps=1, workers=4, suite='obsolete')]:
                (root / 'plan.json').write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    check.replay(root)

    def test_matching_plan_and_replay_timings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = dict(task='fulfillment', model='lead', arms=['auto'], reps=1, workers=2,
                        suite=check.runner.suite_id(check.TASK), fixture=check.runner.fixture_digest(check.TASK))
            (root / 'plan.json').write_text(json.dumps(plan))
            with patch.object(check, 'assess', return_value=True) as assess:
                self.assertTrue(check.replay(root))
                assess.assert_called_once_with(root / 'auto-1', 'auto', 1, plan, False)
                claude = dict(plan, host='claude', arms=['pipeline'])
                (root / 'plan.json').write_text(json.dumps(claude))
                self.assertTrue(check.replay(root))
                assess.assert_called_with(root / 'pipeline-1', 'pipeline', 1, claude, False)
                for bad in (dict(claude, workers=4), dict(claude, arms=['auto']), dict(plan, host='other')):
                    (root / 'plan.json').write_text(json.dumps(bad))
                    with self.assertRaises(ValueError):
                        check.replay(root)
                (root / 'plan.json').write_text(json.dumps(dict(plan, fixture='old')))
                with self.assertRaises(ValueError):
                    check.replay(root)
            for t1, t2, total in [(1, 2, 4), (-1, 4, 3), (1, 2, float('nan'))]:
                phases = [dict(phase=name, wall_s=t) for name, t in zip(check.runner.PHASES, [t1, t2])]
                record = dict(arm='auto', repetition=1, status='pass', phases=phases, wall_s=total)
                (root / 'report.json').write_text(json.dumps(record))
                with self.assertRaisesRegex(ValueError, 'wall time'):
                    check.assess(root, 'auto', 1, plan, False)

    def test_supplemental_checks_fail_closed(self):
        design = dict.fromkeys(check.DECISIONS, True)
        times = dict(routes_ms=1.2, billing_ms=0.5)
        with tempfile.TemporaryDirectory() as tmp, patch.object(check.upgrade, 'stage'):
            for findings, metrics in [(design, times), ({}, times), (design, dict(times, routes_ms=-1)),
                                       (design, dict(times, billing_ms=float('nan')))]:
                with patch.object(check.upgrade, 'sandbox_checks', side_effect=[findings, metrics]):
                    if findings == design and metrics == times:
                        self.assertEqual(check.probes(Path(tmp)), (design, times))
                    else:
                        with self.assertRaises(ValueError):
                            check.probes(Path(tmp))


if __name__ == '__main__':
    unittest.main()
