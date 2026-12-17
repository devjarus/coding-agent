"""Offline checks for the saved worker matrix reader."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import worker_report as wr


class ReportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        plan = dict(arms=['worker2', 'native'], reps=2, host='codex', model='pinned')
        (self.root / 'plan.json').write_text(json.dumps(plan))
        self.path = self.root / 'worker2-1' / 'report.json'
        self.path.parent.mkdir()
        phases = [dict(phase=name, peak_processes=peak, score=dict(
            passed=4, total=4, unit_green=True, detected_regressions=list(wr.FORMATS)))
            for name, peak in zip(wr.PHASES, [2, 1])]
        usage = dict(input_tokens=310, cached_input_tokens=25, output_tokens=10, cost_usd=None,
                     turns=2, commands=8, repeated_commands=2, failed_commands=1, child_calls=0)
        self.data = dict(arm='worker2', repetition=1, phases=phases, status='pass',
                         wall_s=3.5, usage=usage)

    def rows(self):
        self.path.write_text(json.dumps(self.data))
        header, *rows = wr.report(self.root).splitlines()[3:]
        return [dict(zip(header.split('\t'), row.split('\t'))) for row in rows]

    def test_schedule_and_raw_counters(self):
        first, *rest = self.rows()
        self.assertEqual([first['status'], first['peak'], first['wall_s']], ['pass', '2/1', '3.5'])
        self.assertEqual(first['width_or_proof'], 'width-mismatch')
        self.assertEqual(first['shared_commands'], '?')
        self.assertEqual([first[p] for p in wr.PHASES], ['4/4 ok 4/4'] * 2)
        for key, value in self.data['usage'].items():
            self.assertEqual(first[key], '?' if value is None else str(value))
        self.assertEqual({(r['arm'], r['rep']) for r in rest},
                         {('worker2', '2'), ('native', '1'), ('native', '2')})
        self.assertTrue(all(r['status'] == 'missing' and r['commands'] == '?' for r in rest))

    def test_failed_and_interrupted(self):
        self.data['phases'][1]['score']['detected_regressions'].pop()
        self.assertEqual(self.rows()[0]['status'], 'invalid')  # contradicts saved pass
        self.data['status'] = 'fail'
        row = self.rows()[0]
        self.assertEqual([row['status'], row[wr.PHASES[1]]], ['fail', '4/4 ok 3/4'])
        self.data['phases'].pop()
        row = self.rows()[0]
        self.assertEqual([row['status'], row['peak'], row['commands'], row['wall_s']],
                         ['incomplete', '2/?', '?', '?'])

    def test_unit_proof_is_separate_from_artifact_grades(self):
        plan = dict(arms=['pipeline'], reps=1, host='codex', model='pinned')
        (self.root / 'plan.json').write_text(json.dumps(plan))
        self.data.update(arm='pipeline', fresh_unit_proof=False)
        self.path = self.root / 'pipeline-1/report.json'
        self.path.parent.mkdir()
        self.assertEqual(self.rows()[0]['width_or_proof'], 'unverified / review ?')
        self.data.update(fresh_unit_proof=True, review_pass=False, spawn_error=True)
        self.assertEqual(self.rows()[0]['width_or_proof'], 'fresh / review unmet / spawn failed')

    def test_bad_values_and_mismatched_trial(self):
        self.data['usage'].update(child_calls=-1, cost_usd=float('nan'), commands=True)
        row = self.rows()[0]
        self.assertEqual([row[k] for k in ('child_calls', 'cost_usd', 'commands')], ['?'] * 3)
        self.data['repetition'] = 2
        self.assertEqual(self.rows()[0]['status'], 'invalid')

    def test_team_totals_exclude_parent_double_counting(self):
        plan = dict(arms=['mixed'], reps=1, host='codex', model='lead', worker_model='light')
        (self.root / 'plan.json').write_text(json.dumps(plan))
        self.data.update(arm='mixed', fresh_unit_proof=True, review_pass=True)
        self.path = self.root / 'mixed-1/report.json'
        self.path.parent.mkdir()
        for phase in self.data['phases']:
            phase['team'] = dict(thread_id=phase['phase'], verified=True, credits=0.52, input_tokens=880)
        row = self.rows()[0]
        self.assertEqual(row['input_tokens'], '310')
        self.assertEqual(row['team_input_tokens'], '1760')
        self.assertEqual(row['team_est_credits'], '1.040')
        self.assertEqual(row['staffing'], 'verified')
        self.data['phases'][1]['team'] = self.data['phases'][0]['team']
        self.assertEqual(self.rows()[0]['team_est_credits'], '?')
        self.assertEqual(self.rows()[0]['staffing'], 'unverified')
        del self.data['phases'][0]['team']
        self.assertEqual(self.rows()[0]['team_est_credits'], '?')
        self.assertEqual(self.rows()[0]['staffing'], 'unverified')

    def test_cli_still_displays_other_roots(self):
        self.path.write_text('{')
        res = subprocess.run([sys.executable, '-IB', wr.__file__, self.path.parent, self.root],
                             capture_output=True, text=True)
        self.assertEqual(res.returncode, 1)
        self.assertIn('invalid plan', res.stderr)
        self.assertIn('worker2\t1\tinvalid', res.stdout)


if __name__ == '__main__':
    unittest.main()
