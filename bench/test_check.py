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
