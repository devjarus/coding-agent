"""Exercise sandbox timing and failure handling without an installed Docker CLI."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sandbox_probe as probe


class ProbeTests(unittest.TestCase):
    def test_first_sample_is_separate_and_order_rotates(self):
        with patch.object(probe, 'sample', side_effect=[(t, {}) for t in (90, 99, 4, 1, 3, 2)]) as run:
            report = probe.probe(3)
        self.assertTrue(report['ok'])
        self.assertEqual([c.args[0] for c in run.call_args_list],
                         ['plain', 'offline', 'offline', 'plain', 'plain', 'offline'])
        self.assertEqual(report['arms']['offline']['first_ms'], 99)
        self.assertEqual(report['arms']['offline']['subsequent_median_ms'], 3)
        self.assertEqual(report['arms']['plain']['subsequent_median_ms'], 2)

    def test_plain_fixture_and_no_fallback_on_denial(self):
        with patch.object(probe.deps_sandbox, 'run', return_value=125) as runner, \
                patch.object(sys, 'argv', ['probe', '--runs', '2']), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(probe.main(), 1)
        report = json.loads(output.getvalue())
        self.assertFalse(report['ok'])
        self.assertEqual(len(report['arms']['plain']['ms']), 2)
        self.assertEqual(report['arms']['offline'], {'ms': [], 'error': 'command exited 125'})
        runner.assert_called_once()
        self.assertFalse(runner.call_args.args[1].exists())

    def test_zero_exit_without_correct_output_fails(self):
        def wrong(command, root, protected, env):
            (root / 'result.json').write_text('{"total":677}')
            return 0
        with patch.object(probe.deps_sandbox, 'run', side_effect=wrong):
            with self.assertRaisesRegex(ValueError, 'incorrect'):
                probe.sample('offline', None)

    def test_sbx_exec_only_on_requested_running_target(self):
        for listing in (b'[]', b'[{"name":"demo","status":"stopped"}]',
                        b'[{"name":"other","status":"running"}]'):
            with patch.object(subprocess, 'check_output', return_value=listing) as call:
                with self.assertRaisesRegex(ValueError, 'running'):
                    probe.sample('sbx', 'demo')
                call.assert_called_once()
                self.assertEqual(call.call_args.args[0], ['sbx', '--no-input', 'ls', '--json'])
        data = [b'[{"name":"demo","status":"running"}]',
                b'{"total":678,"arch":"arm64","system":"linux","python":"3.11"}']
        with patch.object(subprocess, 'check_output', side_effect=data) as call:
            self.assertEqual(probe.sample('sbx', 'demo')[1]['system'], 'linux')
            self.assertEqual(call.call_args.args[0], [
                'sbx', '--no-input', 'exec', '--no-progress', '--workdir', '/tmp', 'demo',
                'python3', '-IBS', '-c', probe.TASK, '-'])

    def test_partial_failure_never_reports_warm_timings(self):
        sbx_calls = 0

        def interrupted(arm, name):
            nonlocal sbx_calls
            if arm == 'sbx':
                sbx_calls += 1
                if sbx_calls > 1:
                    raise subprocess.CalledProcessError(127, 'sbx')
            return 10, {}

        with patch.object(probe, 'sample', side_effect=interrupted):
            report = probe.probe(3, 'demo')
        self.assertFalse(report['ok'])
        self.assertEqual(report['arms']['sbx']['ms'], [10])
        self.assertNotIn('subsequent_median_ms', report['arms']['sbx'])
        self.assertEqual(report['arms']['sbx']['error'], 'sbx exited 127')


if __name__ == '__main__':
    unittest.main()
