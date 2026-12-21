"""Exercise the CLI across separate processes with isolated repositories."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FRAME = """## intent
goal: Export orders
tiers: unit
test-command-unit: grep -qx csv formats
acceptance:
- Support CSV
## plan
1. Verify exports.
"""


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve() / 'project'
        self.repo.mkdir()
        self.state = self.repo / '.coding-agent'
        self.env = dict(HOME=tmp.name, TMPDIR=tmp.name, PATH=os.environ['PATH'], GIT_CONFIG_NOSYSTEM='1',
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CEILING_DIRECTORIES=str(self.repo.parent))
        self.call('git', 'init', '-q', '--template=')
        (self.repo / '.gitignore').write_text('.coding-agent/\n')
        (self.repo / 'formats').write_text('csv\n')
        self.call('git', 'add', '--', '.gitignore', 'formats')
        self.call('git', '-c', 'user.name=test', '-c', 'user.email=test@local', 'commit', '-qm', 'seed')

    def call(self, *argv, stdin='', ok=True):
        p = subprocess.run(argv, cwd=self.repo, env=self.env, input=stdin, text=True,
                           capture_output=True, timeout=45)
        self.assertEqual(p.returncode == 0, ok, (argv, p.stdout, p.stderr))
        return p.stdout

    def ca(self, *args, **kwargs):
        return self.call('bash', ROOT / 'lib/ca.sh', *args, **kwargs)

    def gate(self, name, expected):
        output = self.call('bash', ROOT / f'gates/{name}.sh', ok=expected != 'block')
        self.assertEqual(json.loads(output)['status'], expected, output)

    def resume(self):
        return json.loads(self.call('bash', ROOT / 'hooks/session-start.sh'))['hookSpecificOutput']['additionalContext']

    def start(self, *args, frame=FRAME):
        return self.ca('start', 'export', *args, '--answer', 'Fixture with CSV', stdin=frame)

    def write_review(self):
        stamp = self.call('bash', '-c', 'source "$1/gates/lib.sh"; echo "reviewed-tree: $(ca_tree_sha)"; '
                          'echo "reviewed-intent: $(ca_intent_sha)"', '_', ROOT)
        (self.state / 'export/review.md').write_text('# fixture review\n' + stamp + '\n## findings\n')

    def review(self):
        self.write_review()
        self.ca('verdict')
        self.gate('reviewed', 'pass')


class Steering(Project):
    def test_review_requires_prior_proof(self):
        self.start('--lane', 'standard', frame=FRAME.replace(
            'tiers: unit', 'tiers: unit, integration\ntest-command-integration: test -s formats'))
        self.call('bash', ROOT / 'lib/record.sh', 'grep -qx csv formats', 'test', 'unit')
        self.write_review()
        self.ca('verdict')
        self.ca('prove')
        self.gate('proven', 'pass')
        self.gate('reviewed', 'block')
        self.review()
        self.ca('prove')
        self.gate('reviewed', 'pass')

    def test_new_verdict_requires_both_review_identities_on_first_freeze(self):
        self.start('--lane', 'standard')
        self.ca('prove')
        self.write_review()
        review = self.state / 'export/review.md'
        complete = review.read_text()
        for header in ('reviewed-tree:', 'reviewed-intent:', 'reviewed-'):
            with self.subTest(header=header):
                review.write_text(''.join(line for line in complete.splitlines(True)
                                          if not line.startswith(header)))
                result = self.ca('verdict')
                self.assertIn('NEXT: reviewed?', result)
                self.assertIn('independent', result)
                self.gate('reviewed', 'block')
        self.review()
        # Editing the transcript cannot turn a new verdict into a legacy one.
        review.write_text('## findings\n')
        self.gate('reviewed', 'block')

    def test_review_expires_after_a_failed_retest_even_if_the_next_run_passes(self):
        # A transient dependency failure changes neither the tree nor the agreement.
        self.start('--lane', 'standard', frame=FRAME.replace(
            'tiers: unit', 'tiers: unit, integration\ntest-command-integration: test -s "$HOME/service"'))
        service = self.repo.parent / 'service'
        service.write_text('ready')
        self.ca('prove')
        self.review()
        service.write_text('')
        self.ca('prove', ok=False)
        self.gate('proven', 'block')
        service.write_text('ready')
        recovery = self.ca('prove')
        self.gate('proven', 'pass')
        self.gate('reviewed', 'block')
        self.assertIn('NEXT: reviewed? — send ca review-brief unchanged to an independent reviewer', recovery)
        # Rerunning the command on the old transcript is not a new review.
        receipts = self.state / 'export/evidence.jsonl'
        before = receipts.read_bytes()
        self.ca('verdict', ok=False)
        self.assertEqual(receipts.read_bytes(), before)
        self.gate('reviewed', 'block')
        self.review()
        self.ca('prove')
        self.gate('reviewed', 'pass')
        # Repeated green proof alone requires no new review.
        self.ca('verdict')
        self.gate('reviewed', 'pass')

    def test_steering_on_identical_files_and_command(self):
        self.start()
        self.ca('prove')
        self.review()
        self.call('bash', ROOT / 'lib/ledger.sh', 'log', 'next: obsolete work')
        self.ca('steer', '--answer', 'Include JSON', stdin=FRAME + '## log\n', ok=False)
        self.gate('proven', 'pass')
        update = FRAME.replace('Support CSV', 'Support CSV and JSON')
        result = self.ca('steer', '--answer', 'Include JSON', stdin=update)
        self.assertIn('NEXT: proven?', result)
        self.assertIn('Include JSON', self.resume())
        self.assertNotIn('obsolete work', self.resume())
        self.gate('proven', 'block')
        self.ca('prove')
        self.ca('verdict')
        self.gate('reviewed', 'block')
        self.ca('steer', '--answer', 'Test both formats', stdin=update.replace(
            'grep -qx csv formats', 'grep -qx csv formats && grep -qx json formats'))
        self.ca('prove', ok=False)
        (self.repo / 'formats').write_text('csv\njson\n')
        self.ca('prove')
        self.review()

    def test_do_not_credit_a_changed_tree(self):
        self.start(frame=FRAME.replace('grep -qx csv formats', 'grep -qx csv formats && echo json > formats'))
        self.ca('prove', ok=False)
        self.gate('proven', 'block')
        event = json.loads((self.state / 'export/evidence.jsonl').read_text())
        self.assertNotEqual(event['exit'], 0)

    def test_unstaged_deletion_can_be_verified(self):
        self.start(frame=FRAME.replace('grep -qx csv formats', 'test ! -f formats'))
        (self.repo / 'formats').unlink()
        self.ca('prove')
        self.gate('proven', 'pass')

    def test_priorities_interrupt_close_and_resume(self):
        self.ca('goals')
        self.assertFalse(self.state.exists())
        self.ca('goals', 'set', 'format', '--outcome', 'Exports', '--success', 'CSV available',
                '--next', 'Ship CSV', '--priority', '2')
        self.ca('goals', 'set', 'reports', '--outcome', 'Reports', '--success', 'Report generated',
                '--next', 'Schedule export', '--priority', '1', '--depends', 'format')
        self.assertIn('blocked by format', self.resume())
        self.ca('start', 'schedule', '--goal', 'reports', ok=False)
        self.assertFalse((self.state / 'CURRENT').exists())
        self.start('--lane', 'quick', '--goal', 'format')
        self.ca('prove')
        self.ca('goals', 'set', 'format', '--status', 'paused')
        self.gate('framed', 'block')
        self.ca('prove', ok=False)
        self.ca('close', '--summary', 'Ready', '--learnings', 'Use CSV', ok=False)
        self.ca('goals', 'set', 'format', '--status', 'open', '--priority', '1')
        self.gate('proven', 'pass')
        self.ca('start', 'fix', '--interrupting', 'Urgent issue')
        self.assertIn('feature: export (interrupted)', self.ca('goals'))
        self.ca('close', '--abandoned', '--summary', 'No incident', '--learnings', 'Local issue')
        self.assertIn('Current goal format', self.resume())
        self.ca('close', '--summary', 'CSV ready', '--learnings', 'CSV available')
        self.assertIn('feature: export (shipped)', self.ca('goals'))
        self.assertIn('blocked by format', self.resume())
        self.ca('goals', 'set', 'format', '--status', 'done', '--progress', 'CSV verified')
        self.assertIn('Suggested reports', self.resume())
        self.ca('start', 'weekly')
        self.ca('goals', 'link', 'reports')
        self.assertIn('Current goal reports', self.resume())
        self.ca('goals', 'set', 'reports', '--status', 'cancelled')
        self.ca('close', '--superseded', '--summary', 'Cancelled', '--learnings', 'Hold reporting')
        self.assertIn('weekly (superseded)', self.ca('goals'))
        self.assertEqual(self.call('git', 'status', '--porcelain'), '')

    def test_release_reuses_checks_and_resumes_at_health(self):
        plan = FRAME.replace('acceptance:', '''deploys: yes
deploy-target: local
deploy-command: echo sent >> .coding-agent/attempts
health-check: test -f .coding-agent/ready
rollback-command: test -f .coding-agent/attempts
acceptance:''')
        self.start(frame=plan)
        release = ('release', '--target', 'local', '--answer', 'Deploy the fixture locally')
        self.ca('release', '--target', 'local', ok=False)
        self.ca('release', '--target', 'elsewhere', '--answer', 'Local only', ok=False)
        self.ca(*release, ok=False)
        self.gate('proven', 'pass')
        self.assertFalse((self.state / 'attempts').exists())
        self.review()
        dirty = self.repo / 'unverified'
        dirty.touch()
        self.ca(*release, ok=False)
        dirty.unlink()
        self.ca(*release, ok=False)
        self.gate('observed', 'block')
        (self.state / 'ready').touch()
        self.ca(*release)
        self.ca(*release)
        self.gate('observed', 'pass')
        self.assertEqual((self.state / 'attempts').read_text(), 'sent\n')
        evidence = (self.state / 'export/evidence.jsonl').read_text().splitlines()
        self.assertEqual([json.loads(row)['kind'] for row in evidence],
                         ['test', 'review', 'deploy', 'observe', 'observe'])


if __name__ == '__main__':
    unittest.main()
