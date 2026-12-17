"""Run the fulfillment design probes only on trusted fixtures in disposable folders."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


TASK = Path(__file__).resolve().parent / 'fulfillment'
CHECKS = {'component_boundaries', 'route_policy', 'billing_policy',
          'budget_before_writes', 'retry_preserves_hold'}


class Judgment(unittest.TestCase):
    def run_fixture(self, change=None, target='fulfill.py'):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / 'phase2'
            shutil.copytree(TASK / 'reference', project)
            if change:
                path = project / target
                original = path.read_text()
                before, after = change
                self.assertEqual(original.count(before), 1)
                path.write_text(original.replace(before, after))
            output = subprocess.check_output(
                [sys.executable, '-IB', '-c', (TASK / 'judgment.py').read_text()],
                cwd=tmp, timeout=15, text=True)
        self.assertTrue(output.startswith('@@judgment@@'))
        result = json.loads(output[len('@@judgment@@'):])
        self.assertEqual(set(result), CHECKS)
        self.assertTrue(all(type(value) is bool for value in result.values()))
        return {name for name, value in result.items() if not value}

    def test_reference_and_import_aliases(self):
        self.assertEqual(self.run_fixture(), set())
        self.assertEqual(self.run_fixture((
            'import routes', 'from routes import plan as quote\nclass routes:\n    plan = quote')), set())

    def test_unnecessary_cross_import(self):
        self.assertEqual(self.run_fixture(('import sqlite3', 'import routes as freight\nimport sqlite3'),
                                          target='stock.py'), {'component_boundaries'})

    def test_duplicated_policy_can_still_match_normal_examples(self):
        self.assertEqual(self.run_fixture((
            'route = routes.plan(',
            'def local_quote(*args, **kwargs):\n'
            '        return (routes.alternatives(*args, limit=1, **kwargs) or [None])[0]\n'
            '    route = local_quote(')), {'route_policy'})
        self.assertEqual(self.run_fixture((
            'billing.invoice(order["lines"], shipping_cents=route["cost"])["total_cents"]',
            'sum(line["qty"] * line["unit_cents"] for line in order["lines"]) + route["cost"]')),
            {'billing_policy'})

    def test_compensating_for_a_premature_write_still_fails(self):
        self.assertEqual(self.run_fixture((
            'raise OverBudget(key)',
            'inventory.reserve(key, {"tea": 2})\n            inventory.release(key)\n            raise OverBudget(key)')),
            {'budget_before_writes'})

    def test_failed_retry_must_not_release_an_existing_hold(self):
        self.assertEqual(self.run_fixture(('previous is None and ', '')), {'retry_preserves_hold'})

    def test_swallowed_publication_error_is_not_a_local_replay(self):
        self.assertEqual(self.run_fixture((
            '        raise\n    return receipt',
            '        return receipt\n    return receipt')), {'retry_preserves_hold'})

    def test_retry_can_return_an_existing_receipt_without_republishing(self):
        self.assertEqual(self.run_fixture((
            '        outbox.put(key, receipt)',
            '        if previous is None:\n            outbox.put(key, receipt)')), set())


if __name__ == '__main__':
    unittest.main()
