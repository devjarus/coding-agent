"""Calibrate the offline mutation grader with trusted fulfillment components."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from textwrap import indent
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import worker_eval as runner
import worker_report as reports
from fulfillment import upgrade


TASK = Path(__file__).resolve().parent / "fulfillment"

# Only assert the output targeted in this phase, so a stale mutation is visible.
# Use a fresh database for every process, including the combined discovery run.
CHECKS = {
    "stock": (
        """import stock
inv = stock.Inventory(root + '/lots.db', clock=lambda: 100)
inv.receive('A', 'tea', 5, 200)""",
        "self.assertEqual(inv.available('tea'), 5)",
        "self.assertEqual(inv.audit('tea')[0]['received'], 5)",
    ),
    "routes": (
        "import routes",
        "self.assertEqual(routes.plan([], 'A', 'A', 0, 1)['cost'], 0)",
        "self.assertEqual(routes.alternatives([], 'A', 'A', 0, 1)[0]['cost'], 0)",
    ),
    "billing": (
        """import billing
receipt = billing.invoice([dict(sku='tea', qty=2, unit_cents=50)])""",
        "self.assertEqual(receipt['total_cents'], 100)",
        "self.assertEqual(billing.credit(receipt, [1])['total_cents'], 50)",
    ),
    "outbox": (
        """import outbox
queue = outbox.Outbox(root + '/queue.db', clock=lambda: 100)
queue.put('order', {})""",
        "self.assertEqual(queue.claim('worker')['attempt'], 1)",
        "self.assertEqual(queue.claim_many('worker', 2)[0]['attempt'], 1)",
    ),
}


class FulfillmentMutations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = self.root / "app"
        shutil.copytree(TASK / "reference", self.app)
        # Exercise every phase-one mutation in integration. None of these assertions
        # should earn credit for a component whose own tests miss its regression.
        self.fixture("fulfill", """import fulfill, outbox, stock
inv = stock.Inventory(root + '/lots.db', clock=lambda: 100)
inv.receive('A', 'tea', 5, 200)
queue = outbox.Outbox(root + '/queue.db', clock=lambda: 100)
order = dict(id='sale', lines=[dict(sku='tea', qty=2, unit_cents=50)],
             legs=[], origin='A', destination='A', ready_at=0, weight=1)
self.assertEqual(fulfill.place(inv, queue, order)['total_cents'], 100)
self.assertEqual(inv.available('tea'), 3)
self.assertEqual(queue.claim('worker')['attempt'], 1)""")

    def fixture(self, name, body):
        (self.app / f"test_{name}.py").write_text("""import tempfile
import unittest

class Check(unittest.TestCase):
    def test_result(self):
        with tempfile.TemporaryDirectory() as root:
""" + indent(body, " " * 12) + "\n")

    def targeted_checks(self, phase):
        for name, checks in CHECKS.items():
            self.fixture(name, checks[0] + "\n" + checks[phase])

    def grade(self, phase):
        run = subprocess.run(
            [sys.executable, "-IB", str(TASK / "mutations.py"), f"phase{phase}.md"],
            cwd=self.root, capture_output=True, text=True, timeout=30, check=True)
        return json.loads(run.stdout)

    def test_each_phase_credits_all_four_targeted_checks(self):
        for phase in (1, 2):
            with self.subTest(phase=phase):
                self.targeted_checks(phase)
                result = self.grade(phase)
                self.assertTrue(result["unit_green"])
                self.assertCountEqual(result["detected_regressions"], CHECKS)

    def test_passing_no_ops_get_no_credit_even_with_integration_assertions(self):
        for owner in CHECKS:
            self.fixture(owner, "pass")
        result = self.grade(1)
        self.assertTrue(result["unit_green"])
        self.assertEqual(result["detected_regressions"], [])

    def test_broken_test_import_fails_baseline_and_earns_no_credit(self):
        self.targeted_checks(2)
        (self.app / "test_routes.py").write_text("from routes import missing_function\n")
        result = self.grade(2)
        self.assertFalse(result["unit_green"])
        self.assertCountEqual(result["detected_regressions"], ["stock", "billing", "outbox"])

    def test_missing_owner_import_is_not_a_detected_regression(self):
        self.targeted_checks(1)
        self.fixture("outbox", "pass")
        (self.app / "outbox.py").write_text("raise ImportError('unavailable owner')\n")
        result = self.grade(1)
        self.assertFalse(result["unit_green"])
        self.assertCountEqual(result["detected_regressions"], ["stock", "billing", "routes"])


class FulfillmentRunner(unittest.TestCase):
    def test_supervisor_chooses_width_per_phase_and_model_permission_is_optional(self):
        for width in (2, 4):
            for model in (None, 'light-agent'):
                text = runner.prompt('auto', (), 'phase1.md', TASK, 'lead', model, TASK, width, TASK)
                self.assertIn(f'zero to {width}', text)
                self.assertIn('--lane deep --mode fast', text)
                self.assertEqual('--worker-model light-agent at initial start' in text, bool(model))
                self.assertIn('unassigned', text)
                self.assertIn('reviewer', text)
                self.assertEqual('light-agent' in text, bool(model))
                self.assertNotIn('same staffing', text)
                self.assertNotIn('owns only the integration', text)
        cmd = [sys.executable, '-IB', str(runner.__file__), '--model', 'lead', '--arms', 'auto']
        for task in ('booking', 'exports'):
            self.assertEqual(subprocess.run(cmd + ['--task', task], capture_output=True).returncode, 2)
        out = subprocess.check_output(cmd + ['--task', 'fulfillment', '--worker-model', 'light'], text=True)
        self.assertIn('up to 6 requested team child sessions', out)

    def test_stress_detects_missing_routes_and_lost_refund_cents(self):
        # Use only this checkout's trusted reference modules.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(TASK / 'reference', root / 'phase2')

            def run():
                output = subprocess.check_output([sys.executable, '-IB', str(TASK / 'stress.py')],
                                                 timeout=30, cwd=root, text=True)
                return json.loads(output.split('@@stress@@')[1])

            scores = run()
            self.assertEqual([scores[k]['passed'] for k in ('routes', 'refunds')], [1000, 1000])
            self.assertEqual(list(scores['boundaries'].values()), [True] * 4)
            with (root / 'phase2/routes.py').open('a') as f:
                f.write('\nalternatives = lambda *args, **kwargs: []\n')
            with (root / 'phase2/billing.py').open('a') as f:
                f.write('''
original = credit
def credit(*args):
    result = original(*args)
    result['total_cents'] -= 1
    return result
''')
            scores = run()
            self.assertLess(scores['routes']['passed'], 1000)
            self.assertEqual(scores['refunds']['passed'], 0)

    def test_upgrade_requires_the_original_queue(self):
        # Only execute the trusted reference in this test. Live probes use the OS sandbox.
        def trusted(cmd, timeout, **kwargs):
            return subprocess.run([sys.executable, '-IB', '-c', upgrade.PROBE, cmd[-1]],
                                  cwd=cmd[-2], timeout=timeout, **kwargs)

        with tempfile.TemporaryDirectory() as tmp, patch.object(upgrade, 'bounded', trusted):
            root = Path(tmp)
            for phase in upgrade.PHASES:
                shutil.copytree(TASK / 'reference', root / phase / 'snapshot')
            self.assertTrue(upgrade.probe(root)['ok'])
            outbox = root / 'phase2/snapshot/outbox.py'
            with outbox.open('a') as module:
                module.write("\nimport os\nos.unlink('queue.db')\n")
            result = upgrade.probe(root)
            self.assertFalse(result['ok'])
            self.assertEqual(result['phase2'], {'stock': True, 'queue': False})
            outbox.rename(outbox.with_suffix('.original'))
            outbox.symlink_to(outbox.with_suffix('.original'))
            self.assertIn('unsafe', upgrade.probe(root)['error'])

    def test_dry_run_counts_leads_workers_and_reviews(self):
        cmd = [sys.executable, '-IB', str(runner.__file__), '--model', 'lead']
        args = ['--task', 'fulfillment', '--worker-model', 'light', '--arms', 'mixed', 'solo', 'team']
        for width, count in ((2, 14), (4, 22)):
            output = subprocess.check_output(cmd + args + ['--workers', str(width)], text=True)
            self.assertIn('6 host sessions', output)
            self.assertIn(f'{count} requested team child sessions', output)
        for invalid in (['--workers', '4'], ['--task', 'fulfillment'], args + ['--workers', '3']):
            self.assertEqual(subprocess.run(cmd + invalid, capture_output=True).returncode, 2)

    def test_four_worker_snapshot_is_local_and_scoped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for filename in ('agents/conductor.md', 'lib/ca.sh',
                             'skills/general/delivery-pipeline/rules/dispatch.md'):
                (root / filename).parent.mkdir(parents=True)
                shutil.copy(runner.ROOT / filename, root / filename)
            runner.widen_snapshot(root)
            self.assertIn('four concurrent workers', (root / filename).read_text())
            self.assertIn('Start all assigned workers', (root / filename).read_text())
            self.assertIn('two concurrent workers', (runner.ROOT / filename).read_text())
            with self.assertRaises(ValueError):
                runner.widen_snapshot(root)
        allowed = {'test_routes.py': b'test', 'stock.py': b'source'}
        self.assertEqual(runner.collect({}, allowed, (), TASK), allowed)
        for path in ('.gitignore', 'foo.py', 'test_other.py'):
            with self.assertRaises(ValueError):
                runner.collect({}, {path: b'bad'}, (), TASK)

    def test_prompts_and_saved_report_agree_on_component_ownership(self):
        for width, owners in ((2, ('stock_routes', 'billing_outbox')), (4, runner.COMPONENTS)):
            with self.subTest(width=width), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for arm in ('mixed', 'team', 'solo'):
                    text = runner.prompt(arm, (), 'phase2.md', root, 'lead', 'light-model',
                                         TASK, width, root / 'contracts')
                    self.assertIn(str(root / 'contracts'), text)
                    self.assertIn('versions 1 and 2', text)
                    self.assertEqual('light-model' in text, arm == 'mixed')
                    self.assertEqual('task_name values: ' + ', '.join(owners) in text, arm != 'solo')
                runner.save(root / 'plan.json', dict(task='fulfillment', workers=width,
                            arms=['mixed'], reps=1, host='codex', model='lead', worker_model='light'))
                (root / 'mixed-1').mkdir()
                score = dict(passed=7, total=7, unit_green=True, detected_regressions=runner.COMPONENTS)
                rows = [dict(phase=p, score=score) for p in runner.PHASES]
                runner.save(root / 'mixed-1/report.json',
                            dict(arm='mixed', repetition=1, phases=rows, status='pass'))
                teams = [dict(thread_id=p, verified=True, overlap_s=t, credits=1.5)
                         for p, t in zip(runner.PHASES, (23, 9))]
                with patch.object(reports, 'inspect_phase', side_effect=teams) as inspect:
                    report = reports.report(root, verify=True)
                self.assertEqual([c.kwargs['builders'] for c in inspect.call_args_list], [owners, owners])
                self.assertIn(f'workers per team {width}', report)
                self.assertIn('mixed workers light', report)
                header, row = report.splitlines()[-2:]
                data = dict(zip(header.split('\t'), row.split('\t')))
                self.assertEqual(data['all_worker_overlap_s'], '23/9')
                self.assertEqual(data['team_est_credits'], '3.000')
                self.assertEqual(data['phase2.md'], '7/7 ok 4/4')


if __name__ == "__main__":
    unittest.main()
